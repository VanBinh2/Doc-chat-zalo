"""Quy trình lọc thông báo thông minh 12 bước (Pipeline) từ tiếp nhận đến thông báo & đồng bộ."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Callable

from app.models.entities import (
    AIAnalysisResult,
    NotificationRecord,
    ShoppingPreference,
    VoucherItem,
    ZaloGroup,
    utc_now_iso,
)
from app.repositories.repositories import (
    GroupRepository,
    LogRepository,
    NotificationRepository,
    PreferenceRepository,
    SettingsRepository,
    SyncQueueRepository,
    VoucherRepository,
)
from app.services.gemini_service import GeminiService
from app.services.offline_filter_service import OfflineFilterService
from app.utils.text_utils import content_hash, normalize_message, parse_group_title_and_sender

if TYPE_CHECKING:
    from app.services.price_tracker_service import PriceTrackerService
    from app.services.security_scanner_service import SecurityScannerService


def is_within_dnd(settings: dict) -> bool:
    """Kiểm tra hiện tại có nằm trong khung giờ Không làm phiền (DND) hay không."""
    if not settings.get("notify_dnd_enabled"):
        return False
    try:
        start_s = str(settings.get("notify_dnd_start", "23:00"))
        end_s = str(settings.get("notify_dnd_end", "07:00"))
        now_t = datetime.now().strftime("%H:%M")
        if start_s <= end_s:
            return start_s <= now_t <= end_s
        return now_t >= start_s or now_t <= end_s
    except Exception:
        return False


class NotificationPipeline:
    """Điều phối xử lý thông báo Zalo & OCR qua đầy đủ các bước lọc, AI, bảo mật, lịch sử giá, lưu trữ và phát thông báo."""

    def __init__(
        self,
        settings_repo: SettingsRepository,
        group_repo: GroupRepository,
        pref_repo: PreferenceRepository,
        voucher_repo: VoucherRepository,
        notif_repo: NotificationRepository,
        sync_queue_repo: SyncQueueRepository,
        log_repo: LogRepository,
        offline_filter: OfflineFilterService,
        gemini: GeminiService,
        notifier_callback: Callable[[VoucherItem, dict], None] | None = None,
        price_tracker: "PriceTrackerService | None" = None,
        security_scanner: "SecurityScannerService | None" = None,
        alert_callback: Callable[[str, str], None] | None = None,
    ) -> None:
        self.settings_repo = settings_repo
        self.group_repo = group_repo
        self.pref_repo = pref_repo
        self.voucher_repo = voucher_repo
        self.notif_repo = notif_repo
        self.sync_queue_repo = sync_queue_repo
        self.log_repo = log_repo
        self.offline_filter = offline_filter
        self.gemini = gemini
        self.notifier_callback = notifier_callback
        self.price_tracker = price_tracker
        self.security_scanner = security_scanner
        self.alert_callback = alert_callback

    def _build_needs_summary(self, group: ZaloGroup | None, prefs: list[ShoppingPreference]) -> str:
        parts: list[str] = []
        if group and not group.use_global_preferences and group.custom_needs.strip():
            parts.append(f"Nhu cầu riêng của nhóm '{group.display_name}': {group.custom_needs.strip()}")
        else:
            for p in prefs:
                desc = p.natural_text.strip() or p.product_name or p.name
                constraints = []
                if p.max_price:
                    constraints.append(f"tối đa {p.max_price:,}đ")
                if p.min_discount_percent:
                    constraints.append(f"giảm từ {p.min_discount_percent}%")
                if p.platform:
                    constraints.append(f"sàn {p.platform}")
                if p.exclude_keywords:
                    constraints.append(f"tránh: {', '.join(p.exclude_keywords)}")
                suffix = f" ({'; '.join(constraints)})" if constraints else ""
                parts.append(f"- {desc}{suffix}")
        if group and group.exclude_keywords:
            parts.append(f"Từ khóa loại trừ của nhóm: {', '.join(group.exclude_keywords)}")
        return "\n".join(parts) or "Giày dép, sneaker, dầu gội, chăm sóc tóc, quần áo, áo thun, áo khoác, quần jean"

    def process_incoming_notification(
        self,
        source_app: str,
        title: str,
        content: str,
        expanded_content: str = "",
        sub_text: str = "",
        notification_key: str = "",
        bypass_group_check: bool = False,
        retry_ignored: bool = False,
    ) -> tuple[str, VoucherItem | None, AIAnalysisResult | None]:
        """
        Thực thi quy trình 12 bước theo thiết kế V6.
        Trả về `(status, voucher_item_or_none, analysis_result_or_none)`.
        """
        settings = self.settings_repo.get_all()
        if not settings.get("app_enabled", True):
            return "IGNORED_DISABLED", None, None

        # 1-2. Kiểm tra ứng dụng nguồn
        src_lower = source_app.lower()
        if not bypass_group_check and "zalo" not in src_lower and "com.zing.zalo" not in src_lower:
            return "IGNORED_OTHER_APP", None, None

        # 3. Tách tên nhóm & ghi nhận nhóm mới phát hiện để người dùng thêm nhanh
        group_name_raw, sender_name = parse_group_title_and_sender(title, sub_text)
        body_raw = expanded_content.strip() or content.strip()
        full_text = normalize_message(body_raw)
        chash = content_hash(f"{group_name_raw}\n{full_text}")
        now = utc_now_iso()

        matched_group = None if bypass_group_check else self.group_repo.match_group_from_title(group_name_raw, title)
        if not bypass_group_check and matched_group is None:
            if group_name_raw:
                self.group_repo.record_discovered_group(group_name_raw, title)
            self.notif_repo.save(
                NotificationRecord(
                    id=f"ntf-{uuid.uuid4().hex[:10]}",
                    source_app=source_app,
                    notification_key=notification_key,
                    group_name_raw=group_name_raw,
                    sender_name=sender_name,
                    title=title,
                    content=content,
                    expanded_content=expanded_content,
                    content_hash=chash,
                    status="IGNORED_UNTRACKED",
                    matched_group_id=None,
                    voucher_id=None,
                    received_at=now,
                )
            )
            return "IGNORED_UNTRACKED", None, None

        # 4-5. Chuẩn hóa & Chống trùng lặp trong khoảng thời gian cấu hình
        dedup_window = int(settings.get("dedup_window_seconds", 3600))
        if not bypass_group_check and not retry_ignored and self.notif_repo.is_duplicate(chash, dedup_window):
            self.notif_repo.save(
                NotificationRecord(
                    id=f"ntf-{uuid.uuid4().hex[:10]}",
                    source_app=source_app,
                    notification_key=notification_key,
                    group_name_raw=group_name_raw,
                    sender_name=sender_name,
                    title=title,
                    content=content,
                    expanded_content=expanded_content,
                    content_hash=chash,
                    status="IGNORED_DUPLICATE",
                    matched_group_id=matched_group.id if matched_group else None,
                    voucher_id=None,
                    received_at=now,
                )
            )
            return "IGNORED_DUPLICATE", None, None

        # 6. Lọc sơ bộ Offline
        prefs = self.pref_repo.list_for_group(matched_group.id if matched_group else "")
        offline_res, should_consult_ai = self.offline_filter.analyze(full_text, matched_group, prefs)

        # 7-8. Kiểm tra hạn mức & Phân tích Gemini nếu cần
        final_res = offline_res
        if (should_consult_ai or (settings.get("ai_enrich_matches", False) and offline_res.is_relevant and offline_res.is_voucher)) and settings.get("ai_enabled", True):
            needs_summary = self._build_needs_summary(matched_group, prefs)
            final_res = self.gemini.analyze_message(full_text, needs_summary, offline_res)

        # 9-10. Chấm điểm & Lưu voucher nếu phù hợp
        if not final_res.is_relevant:
            self.notif_repo.save(
                NotificationRecord(
                    id=f"ntf-{uuid.uuid4().hex[:10]}",
                    source_app=source_app,
                    notification_key=notification_key,
                    group_name_raw=group_name_raw,
                    sender_name=sender_name,
                    title=title,
                    content=content,
                    expanded_content=expanded_content,
                    content_hash=chash,
                    status="IGNORED_NO_MATCH",
                    matched_group_id=matched_group.id if matched_group else None,
                    voucher_id=None,
                    received_at=now,
                )
            )
            return "IGNORED_NO_MATCH", None, final_res

        voucher = VoucherItem(
            id=f"vch-{uuid.uuid4().hex[:10]}",
            product_name=final_res.product_name or full_text[:80],
            category=final_res.category or "Khác",
            brand=final_res.brand,
            original_price=final_res.original_price,
            sale_price=final_res.sale_price,
            discount_percent=final_res.discount_percent,
            voucher_code=final_res.voucher_code,
            platform=final_res.platform,
            product_url=final_res.product_url,
            received_at=now,
            expiry_date=final_res.expiry_date,
            source_group_id=matched_group.id if matched_group else "ocr-manual",
            source_group_name=matched_group.display_name if matched_group else (group_name_raw or "OCR Thủ công"),
            match_score=final_res.score,
            analysis_method=final_res.analysis_method,
            confidence=final_res.confidence,
            reason=final_res.reason,
            raw_message=full_text,
            is_favorite=False,
            content_hash=chash,
        )
        saved_voucher = self.voucher_repo.save(voucher)

        # Kiểm tra bảo mật liên kết/tin nhắn (Security Scanner V7)
        if self.security_scanner is not None:
            try:
                sec_report = self.security_scanner.scan_text(
                    full_text,
                    explicit_url=saved_voucher.product_url,
                    voucher_id=saved_voucher.id,
                    persist=True,
                )
                if sec_report.risk_level in ("MEDIUM", "HIGH"):
                    warn_summary = sec_report.warnings[0] if sec_report.warnings else "Liên kết có dấu hiệu rủi ro."
                    self.log_repo.write("WARNING", "SecurityScanner", f"[{sec_report.risk_level}] {warn_summary}")
                    if sec_report.risk_level == "HIGH":
                        saved_voucher.reason = f"[Cảnh báo link nghi ngờ] {saved_voucher.reason}".strip()
                        saved_voucher = self.voucher_repo.save(saved_voucher)
            except Exception as exc:
                self.log_repo.write("WARNING", "SecurityScanner", f"Lỗi quét bảo mật: {exc}")

        # Ghi nhận lịch sử giá thực tế & đối chiếu Wishlist (Price Tracker V7)
        price_entry = None
        tracker_alerts: list[str] = []
        if self.price_tracker is not None:
            try:
                drop_pct = int(settings.get("price_drop_alert_percent", 10) or 10)
                pt_res = self.price_tracker.record_from_voucher(saved_voucher, price_drop_alert_percent=drop_pct)
                price_entry = pt_res.get("entry")
                tracker_alerts = list(pt_res.get("alerts") or [])
            except Exception as exc:
                self.log_repo.write("WARNING", "PriceTracker", f"Lỗi ghi nhận lịch sử giá: {exc}")

        self.notif_repo.save(
            NotificationRecord(
                id=f"ntf-{uuid.uuid4().hex[:10]}",
                source_app=source_app,
                notification_key=notification_key,
                group_name_raw=group_name_raw,
                sender_name=sender_name,
                title=title,
                content=content,
                expanded_content=expanded_content,
                content_hash=chash,
                status="PROCESSED",
                matched_group_id=matched_group.id if matched_group else None,
                voucher_id=saved_voucher.id,
                received_at=now,
            )
        )

        # 11. Gửi thông báo Smart Voucher AI (tôn trọng DND)
        if not is_within_dnd(settings):
            if self.notifier_callback:
                try:
                    self.notifier_callback(saved_voucher, settings)
                except Exception as exc:
                    self.log_repo.write("WARNING", "Pipeline", f"Không thể gửi thông báo desktop: {exc}")
            if self.alert_callback and tracker_alerts:
                try:
                    self.alert_callback(saved_voucher.product_name, " • ".join(tracker_alerts))
                except Exception:
                    pass

        # 12. Đưa vào hàng đợi đồng bộ Firebase nếu bật (lịch sử giá đồng bộ qua sync_all)
        if settings.get("firebase_enabled") and settings.get("firebase_auto_sync", True):
            self.sync_queue_repo.enqueue(
                "vouchers",
                saved_voucher.content_hash or saved_voucher.id,
                "UPSERT",
                saved_voucher.to_dict(),
            )

        return "PROCESSED", saved_voucher, final_res
