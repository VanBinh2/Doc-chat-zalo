"""Trợ lý mua sắm AI (AI Shopping Assistant) chạy Offline hoặc Gemini Free Tier dựa trên dữ liệu thực tế."""

from __future__ import annotations

import json
import re
from typing import Any

from app.config.settings import DEFAULT_GEMINI_MODEL
from app.models.entities import VoucherItem
from app.repositories.repositories import SettingsRepository, UsageRepository, VoucherRepository
from app.repositories.v7_repositories import PriceHistoryRepository, WishlistRepository
from app.services.gemini_service import GEMINI_BASE_URL, GeminiError, GeminiService
from app.services.price_tracker_service import canonicalize_product, detect_brand
from app.services.security_service import SecurityService
from app.utils.text_utils import extract_price_vnd, norm_vi, redact_pii


class ShoppingAssistantService:
    """Trả lời câu hỏi săn deal dựa CHỈ trên vouchers, wishlist & price_history thật trong SQLite."""

    def __init__(
        self,
        voucher_repo: VoucherRepository,
        price_repo: PriceHistoryRepository,
        wishlist_repo: WishlistRepository,
        settings_repo: SettingsRepository,
        usage_repo: UsageRepository,
        gemini: GeminiService,
        security: SecurityService,
    ) -> None:
        self.voucher_repo = voucher_repo
        self.price_repo = price_repo
        self.wishlist_repo = wishlist_repo
        self.settings_repo = settings_repo
        self.usage_repo = usage_repo
        self.gemini = gemini
        self.security = security

    def _find_matching_vouchers(self, question: str, limit: int = 8) -> tuple[list[VoucherItem], dict[str, Any]]:
        q_norm = norm_vi(question)
        max_price = extract_price_vnd(question)
        tokens = [
            t for t in re.split(r"[^a-z0-9]+", q_norm)
            if len(t) >= 2 and t not in {
                "tim", "mua", "co", "nao", "voucher", "deal", "giam", "gia", "re", "nhat",
                "duoi", "tren", "tu", "den", "cho", "toi", "voi", "khong", "san", "la", "gi",
                "so", "sanh", "kiem", "tra", "nen", "khuyen", "nghi", "tot", "hom", "nay",
            }
        ]
        platform_hint = ""
        for p in ("shopee", "lazada", "tiki", "tiktok", "sendo"):
            if p in q_norm:
                platform_hint = p
                break

        all_vouchers = self.voucher_repo.query(limit=250, sort_by="time")
        scored: list[tuple[float, VoucherItem]] = []
        for v in all_vouchers:
            if max_price and v.sale_price and v.sale_price > max_price:
                continue
            if platform_hint and platform_hint not in norm_vi(v.platform or ""):
                continue
            hay = norm_vi(f"{v.product_name} {v.category} {v.brand or ''} {v.platform or ''} {v.voucher_code or ''} {v.raw_message}")
            hits = sum(1 for tok in tokens if tok in hay)
            if tokens and hits == 0 and not max_price and not platform_hint:
                continue
            score = hits * 2.0 + float(v.match_score or 0.0) + (0.4 if v.is_favorite else 0.0)
            if v.discount_percent:
                score += min(1.0, v.discount_percent / 100.0)
            scored.append((score, v))

        scored.sort(key=lambda pair: (pair[0], -(pair[1].sale_price or 10**9)), reverse=True)
        matched = [v for _, v in scored[:limit]]
        if not matched and all_vouchers and not tokens and not max_price:
            matched = all_vouchers[:limit]

        # Thống kê lịch sử giá thực tế liên quan
        price_summaries: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for v in matched[:5]:
            ckey, _, _ = canonicalize_product(v.product_name, v.brand)
            if ckey in seen_keys:
                continue
            seen_keys.add(ckey)
            rows = self.price_repo.list_by_canonical_key(ckey)
            prices = [int(r.sale_price) for r in rows if r.sale_price and r.sale_price > 0]
            if prices:
                price_summaries.append({
                    "product_name": v.product_name,
                    "samples": len(prices),
                    "min_price": min(prices),
                    "max_price": max(prices),
                    "avg_price": int(round(sum(prices) / len(prices))),
                })

        return matched, {
            "max_price_filter": max_price,
            "platform_filter": platform_hint,
            "price_summaries": price_summaries,
            "wishlist_count": len(self.wishlist_repo.list_enabled()),
        }

    def _build_offline_answer(self, question: str, matched: list[VoucherItem], meta: dict[str, Any]) -> str:
        if not matched:
            filter_desc = []
            if meta.get("max_price_filter"):
                filter_desc.append(f"giá <= {meta['max_price_filter']:,}đ")
            if meta.get("platform_filter"):
                filter_desc.append(f"sàn {meta['platform_filter'].title()}")
            extra = f" ({', '.join(filter_desc)})" if filter_desc else ""
            return (
                f"Không tìm thấy voucher nào trong cơ sở dữ liệu hiện tại khớp với yêu cầu{extra}.\n"
                "Gợi ý: Hãy mở rộng mức giá, kiểm tra lại từ khóa hoặc thu thập thêm thông báo từ nhóm Zalo."
            )

        lines = [f"Tìm thấy {len(matched)} voucher thực tế phù hợp trong cơ sở dữ liệu cục bộ:"]
        for idx, v in enumerate(matched, start=1):
            price_str = f"{v.sale_price:,}đ" if v.sale_price else "Chưa rõ giá"
            disc_str = f" (-{v.discount_percent}%)" if v.discount_percent else ""
            code_str = f" | Mã: {v.voucher_code}" if v.voucher_code else ""
            plat_str = f" | Sàn: {v.platform}" if v.platform else ""
            brand = detect_brand(v.product_name, v.brand)
            brand_str = f" [{brand}]" if brand else ""
            lines.append(
                f"{idx}. {v.product_name}{brand_str}: {price_str}{disc_str}{code_str}{plat_str} "
                f"(Nhóm: {v.source_group_name or 'N/A'})"
            )

        best_priced = [v for v in matched if v.sale_price and v.sale_price > 0]
        if best_priced:
            cheapest = min(best_priced, key=lambda x: int(x.sale_price or 10**9))
            lines.append(
                f"\nĐáng chú ý nhất về giá: {cheapest.product_name} ({cheapest.sale_price:,}đ"
                + (f", mã {cheapest.voucher_code}" if cheapest.voucher_code else "")
                + ")."
            )

        summaries = meta.get("price_summaries") or []
        if summaries:
            lines.append("\nĐối chiếu lịch sử giá đã ghi nhận:")
            for s in summaries[:3]:
                lines.append(
                    f"- {s['product_name']}: Thấp nhất {s['min_price']:,}đ | Trung bình {s['avg_price']:,}đ "
                    f"| Cao nhất {s['max_price']:,}đ ({s['samples']} lần ghi nhận)"
                )
        return "\n".join(lines)

    def ask(self, question: str, use_ai: bool = True) -> dict[str, Any]:
        """Trả lời câu hỏi mua sắm của người dùng. Chia sẻ quota Gemini với GeminiService."""
        q = (question or "").strip()
        if not q:
            return {
                "answer": "Vui lòng nhập câu hỏi (ví dụ: 'Có mã giảm giày Nike dưới 1 triệu không?' hoặc 'So sánh giá dầu gội Clear').",
                "mode": "OFFLINE",
                "vouchers": [],
                "used_ai": False,
            }

        matched, meta = self._find_matching_vouchers(q, limit=8)
        offline_answer = self._build_offline_answer(q, matched, meta)
        settings = self.settings_repo.get_all()

        if not use_ai or not settings.get("ai_enabled", True):
            return {
                "answer": offline_answer,
                "mode": "OFFLINE",
                "vouchers": matched,
                "used_ai": False,
            }

        api_key = self.security.get_secret("gemini_api_key").strip()
        if not api_key:
            return {
                "answer": offline_answer + "\n\n(Đang chạy Offline vì chưa cấu hình Gemini API Key.)",
                "mode": "OFFLINE",
                "vouchers": matched,
                "used_ai": False,
            }

        reserved, reserve_reason = self.gemini._reserve_daily_quota()
        if not reserved:
            return {
                "answer": offline_answer + f"\n\n(Chuyển sang chế độ Offline: {reserve_reason}.)",
                "mode": "OFFLINE_LIMIT",
                "vouchers": matched,
                "used_ai": False,
            }

        # Chỉ gửi tối đa dữ liệu ứng viên thực tế đã rút gọn (không gửi toàn bộ lịch sử Zalo)
        candidates_payload = [
            {
                "id": v.id,
                "product_name": redact_pii(v.product_name)[:120],
                "brand": detect_brand(v.product_name, v.brand),
                "category": v.category,
                "sale_price": v.sale_price,
                "original_price": v.original_price,
                "discount_percent": v.discount_percent,
                "voucher_code": v.voucher_code,
                "platform": v.platform,
                "expiry_date": v.expiry_date,
                "source_group": v.source_group_name,
            }
            for v in matched
        ]
        wishlist_payload = [
            {"name": w.name, "brand": w.brand, "target_price": w.target_price, "max_budget": w.max_budget}
            for w in self.wishlist_repo.list_enabled()[:10]
        ]

        system_instruction = (
            "Bạn là Trợ lý Mua sắm của Smart Voucher AI trên thiết bị người dùng. "
            "CHỈ ĐƯỢC phép trả lời dựa trên danh sách VOUCHER THỰC TẾ, LỊCH SỬ GIÁ và WISHLIST được cung cấp bên dưới. "
            "TUYỆT ĐỐI KHÔNG tự bịa sản phẩm, giá, mã voucher hay đường link không có trong dữ liệu nguồn. "
            "Nếu không có deal phù hợp, hãy nói rõ là không có trong dữ liệu hiện tại."
        )
        user_prompt = (
            f"Câu hỏi của người dùng: {json.dumps(redact_pii(q)[:400], ensure_ascii=False)}\n"
            f"Voucher ứng viên thực tế: {json.dumps(candidates_payload, ensure_ascii=False)}\n"
            f"Thống kê lịch sử giá: {json.dumps(meta.get('price_summaries') or [], ensure_ascii=False)}\n"
            f"Wishlist đang theo dõi: {json.dumps(wishlist_payload, ensure_ascii=False)}\n"
            "Hãy trả lời ngắn gọn, rõ ràng bằng tiếng Việt, nêu rõ mã voucher, giá giảm và khuyên nên chọn deal nào nếu có."
        )

        model = str(settings.get("gemini_model") or DEFAULT_GEMINI_MODEL).strip()
        if not re.fullmatch(r"[\w.-]+", model):
            model = DEFAULT_GEMINI_MODEL
        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 650},
        }
        try:
            resp = self.gemini._http_json(
                f"{GEMINI_BASE_URL}/models/{model}:generateContent",
                api_key,
                payload=payload,
                timeout=int(settings.get("gemini_timeout_seconds", 20) or 20),
            )
            candidates = resp.get("candidates") or []
            if not candidates:
                raise GeminiError("EMPTY_RESPONSE", "Gemini không trả về nội dung.")
            text = str(candidates[0]["content"]["parts"][0]["text"] or "").strip()
            if not text:
                raise GeminiError("EMPTY_RESPONSE", "Phản hồi trống.")
            return {
                "answer": text,
                "mode": "GEMINI",
                "vouchers": matched,
                "used_ai": True,
            }
        except GeminiError as exc:
            self.usage_repo.increment("offline_fallbacks")
            return {
                "answer": offline_answer + f"\n\n(Đã tự động chuyển sang Offline: {exc.message})",
                "mode": f"OFFLINE_FALLBACK ({exc.code})",
                "vouchers": matched,
                "used_ai": False,
            }
        except Exception as exc:
            self.usage_repo.increment("offline_fallbacks")
            return {
                "answer": offline_answer + f"\n\n(Lỗi trợ lý AI, dùng kết quả Offline: {exc})",
                "mode": "OFFLINE_FALLBACK",
                "vouchers": matched,
                "used_ai": False,
            }
