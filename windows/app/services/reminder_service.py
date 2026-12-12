"""Dịch vụ lịch nhắc Voucher (Reminder Scheduler) có khôi phục sau khởi động lại và chống trùng lặp."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app.models.entities import ReminderItem, VoucherItem, utc_now_iso
from app.repositories.repositories import LogRepository, SettingsRepository
from app.repositories.v7_repositories import ReminderRepository

LEAD_MINUTE_PRESETS = (5, 15, 30, 60, 1440)  # 5 phút, 15 phút, 30 phút, 1 giờ, 1 ngày


def parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt)
            if "%H" not in fmt:
                dt = dt.replace(hour=23, minute=59)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


class ReminderService:
    """Quản lý lịch nhắc trên Windows Desktop; tự động khôi phục lịch chờ khi mở lại app."""

    OS_TOLERANCE_NOTE = (
        "Lưu ý hệ điều hành: Bộ lập lịch Windows kiểm tra định kỳ khi ứng dụng chạy nền "
        "(không cam kết chính xác tuyệt đối từng phút khi máy ở chế độ ngủ/Sleep)."
    )

    def __init__(
        self,
        repo: ReminderRepository,
        settings_repo: SettingsRepository,
        logs: LogRepository | None = None,
        dispatch_callback: Callable[[ReminderItem], None] | None = None,
    ) -> None:
        self.repo = repo
        self.settings_repo = settings_repo
        self.logs = logs
        self.dispatch_callback = dispatch_callback

    def create_reminder(
        self,
        title: str,
        trigger_at_iso: str,
        reminder_type: str = "CUSTOM",
        lead_minutes: int = 15,
        voucher_id: str = "",
    ) -> ReminderItem:
        dt = parse_iso_utc(trigger_at_iso)
        if dt is None:
            raise ValueError("Thời gian nhắc không hợp lệ (dùng định dạng YYYY-MM-DD HH:MM hoặc ISO-8601).")
        iso_trigger = dt.replace(microsecond=0).isoformat()
        nkey = f"{voucher_id}:{reminder_type}:{lead_minutes}:{iso_trigger}"
        existing = self.repo.find_by_notification_key(nkey)
        if existing and not existing.cancelled:
            return existing
        item = ReminderItem(
            id=f"rem-{uuid.uuid4().hex[:10]}",
            voucher_id=voucher_id,
            title=title.strip(),
            reminder_type=reminder_type,
            lead_minutes=int(lead_minutes),
            trigger_at=iso_trigger,
            triggered=False,
            cancelled=False,
            notification_key=nkey,
        )
        return self.repo.upsert(item)

    def create_from_voucher_expiry(
        self,
        voucher: VoucherItem,
        lead_minutes: int = 15,
        reminder_type: str = "EXPIRY",
        target_time_raw: str | None = None,
    ) -> ReminderItem:
        base_dt = parse_iso_utc(target_time_raw or voucher.expiry_date)
        if base_dt is None:
            raise ValueError("Voucher chưa có hạn sử dụng / giờ bắt đầu sale hợp lệ. Hãy chọn hẹn giờ tùy chỉnh.")
        trig_dt = base_dt - timedelta(minutes=max(0, int(lead_minutes)))
        prefix = "Sắp hết hạn" if reminder_type == "EXPIRY" else "Sắp bắt đầu sale"
        code_part = f" (Mã: {voucher.voucher_code})" if voucher.voucher_code else ""
        title = f"{prefix}: {voucher.product_name}{code_part}"
        return self.create_reminder(
            title=title,
            trigger_at_iso=trig_dt.replace(microsecond=0).isoformat(),
            reminder_type=reminder_type,
            lead_minutes=lead_minutes,
            voucher_id=voucher.id,
        )

    def update_reminder(self, reminder_id: str, new_title: str, new_trigger_at: str, lead_minutes: int) -> ReminderItem:
        cur = self.repo.get_by_id(reminder_id)
        if not cur:
            raise ValueError("Không tìm thấy lịch nhắc cần sửa.")
        dt = parse_iso_utc(new_trigger_at)
        if dt is None:
            raise ValueError("Thời gian nhắc mới không hợp lệ.")
        cur.title = new_title.strip() or cur.title
        cur.trigger_at = dt.replace(microsecond=0).isoformat()
        cur.lead_minutes = int(lead_minutes)
        cur.triggered = False
        cur.cancelled = False
        cur.notification_key = f"{cur.voucher_id}:{cur.reminder_type}:{cur.lead_minutes}:{cur.trigger_at}"
        return self.repo.upsert(cur)

    def cancel_reminder(self, reminder_id: str) -> None:
        self.repo.cancel(reminder_id)

    def restore_pending_count(self) -> int:
        pending = [r for r in self.repo.list_all(include_cancelled=False) if not r.triggered]
        if self.logs and pending:
            self.logs.write("INFO", "ReminderService", f"Đã khôi phục {len(pending)} lịch nhắc đang chờ.")
        return len(pending)

    def poll_due_reminders(self, now_iso: str | None = None) -> list[ReminderItem]:
        """Kiểm tra và phát các lịch nhắc đến hạn (đảm bảo mỗi lịch chỉ phát 1 lần nhờ triggered=1)."""
        due = self.repo.list_due(now_iso or utc_now_iso())
        dispatched: list[ReminderItem] = []
        for rem in due:
            self.repo.mark_triggered(rem.id)
            rem.triggered = True
            if self.dispatch_callback:
                try:
                    self.dispatch_callback(rem)
                except Exception as exc:
                    if self.logs:
                        self.logs.write("WARNING", "ReminderService", f"Lỗi phát thông báo nhắc: {exc}")
            if self.logs:
                self.logs.write("INFO", "ReminderService", f"Đã nhắc: {rem.title}")
            dispatched.append(rem)
        return dispatched
