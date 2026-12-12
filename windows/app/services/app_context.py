"""Khởi tạo và kết nối toàn bộ dịch vụ, kho dữ liệu V7.0, ConfigManager và luồng xử lý của Smart Voucher AI."""

from __future__ import annotations

import logging
import hashlib
import os
import shutil
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.config.settings import (
    ConfigManager,
    DEFAULT_SETTINGS,
    compute_operating_mode,
    ensure_data_subdirectories,
    get_base_dir,
    get_data_dir,
)
from app.database.db_manager import DatabaseManager
from app.models.entities import VoucherItem, utc_now_iso
from app.repositories.repositories import (
    DashboardRepository,
    GroupRepository,
    LogRepository,
    NotificationRepository,
    PreferenceRepository,
    SettingsRepository,
    SyncQueueRepository,
    UsageRepository,
    VoucherRepository,
)
from app.repositories.v7_repositories import (
    AILearningRepository,
    BudgetRepository,
    PriceHistoryRepository,
    ReminderRepository,
    SecurityScanRepository,
    TombstoneRepository,
    WishlistRepository,
)
from app.services.ai_learning_service import AILearningService
from app.services.environment_service import EnvironmentService
from app.services.firebase_service import FirebaseService
from app.services.gemini_service import GeminiService
from app.services.notification_pipeline import NotificationPipeline
from app.services.offline_filter_service import OfflineFilterService
from app.services.price_tracker_service import PriceTrackerService
from app.services.reminder_service import ReminderService
from app.services.security_scanner_service import SecurityScannerService
from app.services.security_service import SecurityService
from app.services.shopping_assistant_service import ShoppingAssistantService
from app.services.update_manager_service import UpdateManagerService
from app.services.windows_listener import WindowsNotificationListenerService, dispatch_windows_toast


class _SecretSanitizingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        record.msg = SecurityService.sanitize_log_text(msg)
        record.args = ()
        return True


def _setup_file_logger(logs_dir: Path) -> logging.Logger:
    log_path = (logs_dir / "app.log").resolve()
    logger_id = hashlib.sha256(os.path.normcase(str(log_path)).encode("utf-8")).hexdigest()
    logger = logging.getLogger(f"SmartVoucherAI.{logger_id}")
    logger.propagate = False
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8", delay=True)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    handler.addFilter(_SecretSanitizingFilter())
    logger.addHandler(handler)
    return logger


def _relocate_legacy_v6_db(data_dir: Path, target_db: Path) -> None:
    """Tự động di chuyển smart_voucher_v6.db từ thư mục gốc V6 vào thư mục database/ nếu tồn tại."""
    old_db = data_dir / "smart_voucher_v6.db"
    if old_db.exists() and not target_db.exists():
        target_db.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(old_db), str(target_db))
        for suffix in ("-wal", "-shm"):
            side = Path(str(old_db) + suffix)
            if side.exists():
                shutil.move(str(side), str(target_db) + suffix)


def _dispatch_windows_alert_toast(title: str, body: str) -> None:
    if os.name != "nt":
        return
    try:
        from winotify import Notification, audio

        toast = Notification(app_id="Smart Voucher AI V7.0", title=title[:80], msg=body[:200], duration="long")
        toast.set_audio(audio.Default, loop=False)
        toast.show()
    except Exception:
        pass


class AppContext:
    """Container trung tâm giúp giao diện Windows và bộ test chia sẻ chung kiến trúc lõi V7.0."""

    def __init__(self, data_dir: Path | None = None, legacy_dir: Path | None = None) -> None:
        self.base_dir = get_base_dir()
        self.data_dir = get_data_dir(data_dir)
        self.dirs = ensure_data_subdirectories(self.data_dir)
        self.config_manager = ConfigManager(self.data_dir)
        self.file_logger = _setup_file_logger(self.dirs["logs"])

        self.security = SecurityService(self.data_dir)
        if self.security.get_secret("firebase_password"):
            self.security.delete_secret("firebase_password")

        db_path = self.dirs["database"] / "smart_voucher_v6.db"
        _relocate_legacy_v6_db(self.data_dir, db_path)
        self.db = DatabaseManager(db_path)

        # Di trú tự động dữ liệu V5 nếu tìm thấy
        for candidate in [legacy_dir, self.base_dir, self.base_dir.parent]:
            if candidate and (
                (candidate / "config.json").exists()
                or (candidate / "history.db").exists()
                or (candidate / "quota.db").exists()
            ):
                self.db.migrate_from_v5(candidate, self.security)
                break

        self.settings_repo = SettingsRepository(self.db)
        self.group_repo = GroupRepository(self.db)
        self.pref_repo = PreferenceRepository(self.db)
        self.voucher_repo = VoucherRepository(self.db)
        self.notif_repo = NotificationRepository(self.db)
        self.usage_repo = UsageRepository(self.db)
        self.sync_queue_repo = SyncQueueRepository(self.db)
        self.log_repo = LogRepository(self.db)
        self.dashboard_repo = DashboardRepository(self.db)

        # V7.0 Repositories
        self.tombstone_repo = TombstoneRepository(self.db)
        self.price_repo = PriceHistoryRepository(self.db)
        self.wishlist_repo = WishlistRepository(self.db)
        self.reminder_repo = ReminderRepository(self.db)
        self.learning_repo = AILearningRepository(self.db)
        self.budget_repo = BudgetRepository(self.db)
        self.security_scan_repo = SecurityScanRepository(self.db)

        self.offline_filter = OfflineFilterService()
        self.gemini = GeminiService(self.settings_repo, self.usage_repo, self.security, self.log_repo)
        self.price_tracker = PriceTrackerService(self.price_repo, self.wishlist_repo)
        self.security_scanner = SecurityScannerService(self.security_scan_repo)
        self.reminder_service = ReminderService(
            self.reminder_repo,
            self.settings_repo,
            logs=self.log_repo,
            dispatch_callback=lambda rem: _dispatch_windows_alert_toast("Nhắc lịch Voucher", rem.title),
        )
        self.ai_learning = AILearningService(
            self.learning_repo,
            self.pref_repo,
            self.wishlist_repo,
            self.budget_repo,
            self.settings_repo,
        )
        self.assistant = ShoppingAssistantService(
            self.voucher_repo,
            self.price_repo,
            self.wishlist_repo,
            self.settings_repo,
            self.usage_repo,
            self.gemini,
            self.security,
        )
        self.update_manager = UpdateManagerService(self.settings_repo, self.data_dir)
        self.firebase = FirebaseService(
            self.settings_repo,
            self.group_repo,
            self.pref_repo,
            self.voucher_repo,
            self.usage_repo,
            self.sync_queue_repo,
            self.security,
            self.log_repo,
            tombstone_repo=self.tombstone_repo,
            price_repo=self.price_repo,
            wishlist_repo=self.wishlist_repo,
            reminder_repo=self.reminder_repo,
            budget_repo=self.budget_repo,
        )
        self.pipeline = NotificationPipeline(
            settings_repo=self.settings_repo,
            group_repo=self.group_repo,
            pref_repo=self.pref_repo,
            voucher_repo=self.voucher_repo,
            notif_repo=self.notif_repo,
            sync_queue_repo=self.sync_queue_repo,
            log_repo=self.log_repo,
            offline_filter=self.offline_filter,
            gemini=self.gemini,
            notifier_callback=dispatch_windows_toast,
            price_tracker=self.price_tracker,
            security_scanner=self.security_scanner,
            alert_callback=_dispatch_windows_alert_toast,
        )
        self.listener = WindowsNotificationListenerService(self.pipeline, self.log_repo)
        self.env = EnvironmentService(self)

        # Khôi phục lịch nhắc & dọn dẹp bản ghi quá hạn
        self.reminder_service.restore_pending_count()
        retention = int(self.settings_repo.get("retention_days", 90) or 90)
        self.db.cleanup_old_records(retention)
        self.sync_config_file()

    def _enqueue_delete_with_tombstone(self, entity_type: str, entity_id: str) -> None:
        self.tombstone_repo.record_delete(entity_type, entity_id)
        if self.settings_repo.get("firebase_enabled") and self.settings_repo.get("firebase_auto_sync", True):
            self.sync_queue_repo.enqueue(
                entity_type,
                entity_id,
                "DELETE",
                {"deleted": True, "deleted_at": utc_now_iso()},
            )

    def delete_group_with_sync(self, group_id: str) -> None:
        self.group_repo.delete(group_id)
        self._enqueue_delete_with_tombstone("groups", group_id)

    def delete_preference_with_sync(self, pref_id: str) -> None:
        self.pref_repo.delete(pref_id)
        self._enqueue_delete_with_tombstone("preferences", pref_id)

    def delete_voucher_with_sync(self, voucher: VoucherItem) -> None:
        doc_key = voucher.content_hash or voucher.id
        self.voucher_repo.delete(voucher.id)
        self._enqueue_delete_with_tombstone("vouchers", doc_key)

    def set_favorite_with_sync(self, voucher: VoucherItem, fav: bool) -> None:
        self.voucher_repo.set_favorite(voucher.id, fav)
        voucher.is_favorite = fav
        doc_key = voucher.content_hash or voucher.id
        if fav:
            if self.settings_repo.get("firebase_enabled") and self.settings_repo.get("firebase_auto_sync", True):
                self.sync_queue_repo.enqueue(
                    "favorites",
                    doc_key,
                    "UPSERT",
                    {"voucherHash": doc_key, "productName": voucher.product_name, "updatedAt": utc_now_iso()},
                )
        else:
            self._enqueue_delete_with_tombstone("favorites", doc_key)

    def delete_wishlist_with_sync(self, wid: str) -> None:
        self.wishlist_repo.delete(wid)
        self._enqueue_delete_with_tombstone("wishlist", wid)

    def delete_reminder_with_sync(self, rid: str) -> None:
        self.reminder_repo.delete(rid)
        self._enqueue_delete_with_tombstone("reminders", rid)

    def delete_budget_with_sync(self, bid: str) -> None:
        self.budget_repo.delete(bid)
        self._enqueue_delete_with_tombstone("budgets", bid)

    def get_operating_mode(self) -> str:
        s = self.settings_repo.get_all()
        fb_configured = bool(
            str(s.get("firebase_project_id") or "").strip()
            and str(s.get("firebase_web_api_key") or "").strip()
        )
        return compute_operating_mode(
            has_gemini_key=self.security.has_gemini_key(),
            ai_enabled=bool(s.get("ai_enabled", True)),
            firebase_configured=fb_configured,
            firebase_signed_in=self.firebase.is_signed_in(),
        )

    def sync_config_file(self) -> dict[str, Any]:
        """Ghi nhận cấu trúc config.json chuẩn V7.0 (không chứa bất kỳ khóa bí mật nào)."""
        settings = self.settings_repo.get_all()
        mode = self.get_operating_mode()
        if settings.get("operating_mode") != mode:
            self.settings_repo.set_many({"operating_mode": mode})
            settings["operating_mode"] = mode
        return self.config_manager.sync_from_settings(
            settings=settings,
            has_gemini_key=self.security.has_gemini_key(),
            firebase_signed_in=self.firebase.is_signed_in(),
        )

    def reset_configuration_defaults(self) -> None:
        """Khôi phục cấu hình mặc định (giữ lịch sử voucher & nhóm đã cấu hình)."""
        self.listener.stop()
        self.firebase.clear_local_config()
        self.security.delete_secret("gemini_api_key")
        defaults = dict(DEFAULT_SETTINGS)
        defaults["device_id"] = str(self.settings_repo.get("device_id") or "")
        self.settings_repo.set_many(defaults)
        self.config_manager.reset_defaults()
        self.sync_config_file()
        self.log_repo.write("INFO", "ConfigManager", "Đã khôi phục cấu hình mặc định theo yêu cầu người dùng.")

    def wipe_all_personal_data(self) -> None:
        """Xóa sạch dữ liệu cá nhân, bí mật và toàn bộ lịch sử cục bộ V7.0."""
        self.listener.stop()
        self.security.clear_all_secrets()
        tables = (
            "groups", "preferences", "notifications", "vouchers", "favorites",
            "ai_usage", "ai_cache", "sync_queue", "logs", "discovered_groups",
            "price_history", "wishlist_items", "reminders", "ai_learning_events",
            "budgets", "tombstones", "security_scans",
        )
        with self.db.connection() as conn:
            for tbl in tables:
                conn.execute(f"DELETE FROM {tbl}")
            conn.execute("DELETE FROM settings")
        self.db._init_schema()
        self.config_manager.reset_defaults()
        self.sync_config_file()

    def close(self) -> None:
        """Dừng listener nền và đóng toàn bộ file log handler trước khi thoát hoặc dọn dẹp."""
        try:
            self.listener.stop()
            th = getattr(self.listener, "_thread", None)
            if th is not None and th.is_alive():
                th.join(timeout=1.5)
        except Exception:
            pass
        logger = getattr(self, "file_logger", None)
        if logger is not None:
            for handler in list(logger.handlers):
                try:
                    handler.flush()
                except Exception:
                    pass
                try:
                    logger.removeHandler(handler)
                finally:
                    handler.close()
