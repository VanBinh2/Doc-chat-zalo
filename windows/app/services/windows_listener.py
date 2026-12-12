"""Trình lắng nghe thông báo Windows (WinRT UserNotificationListener) và bộ phát thông báo thông minh."""

from __future__ import annotations

import asyncio
import hashlib
from collections import OrderedDict
import os
import subprocess
import threading
from typing import Any, Callable

from app.models.entities import VoucherItem
from app.repositories.repositories import LogRepository
from app.services.notification_pipeline import NotificationPipeline

def notification_fingerprint(app: str, title: str, content: str) -> str:
    return hashlib.sha256(repr((app, title, content)).encode("utf-8")).hexdigest()

def check_zalo_desktop_running() -> tuple[bool, str]:
    """Kiểm tra tiến trình Zalo.exe có đang chạy trên Windows hay không."""
    if os.name != "nt":
        return False, "Không phải môi trường Windows (chỉ kiểm tra được trên Windows 10/11)."
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq Zalo.exe"],
            text=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=0x08000000,
        )
        running = "zalo.exe" in out.lower()
        return running, "Zalo Desktop đang chạy" if running else "Chưa thấy Zalo.exe đang chạy"
    except Exception as exc:
        return False, f"Không thể kiểm tra Zalo.exe: {exc}"


def dispatch_windows_toast(voucher: VoucherItem, settings: dict[str, Any]) -> None:
    """Hiển thị thông báo Windows Toast khi phát hiện voucher phù hợp."""
    if os.name != "nt":
        return
    try:
        from winotify import Notification, audio

        price_txt = f"{voucher.sale_price:,}đ" if voucher.sale_price else "Xem giá"
        disc_txt = f" (-{voucher.discount_percent}%)" if voucher.discount_percent else ""
        code_txt = f" | Mã: {voucher.voucher_code}" if voucher.voucher_code else ""
        title = f"{voucher.product_name[:60]} • {price_txt}{disc_txt}"
        body = f"[{voucher.source_group_name}]{code_txt}\n{voucher.reason[:140]}"

        from app.services.zalo_open import toast_protocol_available, PROTOCOL
        launch = PROTOCOL + "://open" if toast_protocol_available() else ""
        toast = Notification(
            app_id="Smart Voucher AI V7.0",
            title=title,
            msg=body,
            duration="long",
            launch=launch,
        )
        if settings.get("notify_sound", True):
            toast.set_audio(audio.Default, loop=False)
        if launch:
            toast.add_actions(label="Mở Zalo", launch=launch)
        # Không mở URL trực tiếp từ toast; dùng màn hình voucher để xác nhận.
        toast.show()
    except Exception:
        pass


class WindowsNotificationListenerService:
    """Quản lý vòng đời theo dõi thông báo Zalo qua Windows Notification Listener API."""

    def __init__(
        self,
        pipeline: NotificationPipeline,
        logs: LogRepository,
        on_voucher_found: Callable[[VoucherItem], None] | None = None,
        on_status_change: Callable[[str], None] | None = None,
    ) -> None:
        self.pipeline = pipeline
        self.logs = logs
        self.on_voucher_found = on_voucher_found
        self.on_status_change = on_status_change
        self._running = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._last_access_status = "Chưa kiểm tra"
        self._seen_win_ids: OrderedDict[int, str] = OrderedDict()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def last_access_status(self) -> str:
        return self._last_access_status

    async def check_permission_async(self) -> tuple[bool, str]:
        """Kiểm tra quyền đọc thông báo thực tế từ Windows OS (không giả lập)."""
        if os.name != "nt":
            self._last_access_status = "Không hỗ trợ ngoài Windows"
            return False, self._last_access_status
        try:
            from winrt.windows.ui.notifications.management import UserNotificationListener, UserNotificationListenerAccessStatus

            listener = UserNotificationListener.current
            access = await listener.request_access_async()
            if access == UserNotificationListenerAccessStatus.ALLOWED:
                self._last_access_status = "Đã cấp quyền (Allowed)"
                return True, self._last_access_status
            if access == UserNotificationListenerAccessStatus.DENIED:
                self._last_access_status = "Bị từ chối (Denied) — Cần bật quyền thông báo hoặc chạy bản đóng gói MSIX"
                return False, self._last_access_status
            self._last_access_status = f"Chưa xác định ({access}) — Windows yêu cầu Package Identity (MSIX) để cấp quyền"
            return False, self._last_access_status
        except ImportError:
            self._last_access_status = "Thiếu thư viện winrt-Windows.UI.Notifications.Management"
            return False, self._last_access_status
        except Exception as exc:
            self._last_access_status = f"Lỗi kiểm tra quyền WinRT: {exc}"
            return False, self._last_access_status

    def check_permission_sync(self) -> tuple[bool, str]:
        return asyncio.run(self.check_permission_async())

    def start(self) -> tuple[bool, str]:
        if self._thread and self._thread.is_alive():
            return self._running, "Trình lắng nghe đang hoạt động."
        if os.name != "nt":
            msg = "WinRT Notification Listener chỉ chạy trên Windows 10/11."
            self._last_access_status = msg
            return False, msg

        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, name="WinNotificationListener", daemon=True)
        self._thread.start()
        return True, "Đã khởi động luồng lắng nghe thông báo Windows."

    def stop(self) -> None:
        self._running = False
        self._stop_event.set()
        if self.on_status_change:
            self.on_status_change("Đã dừng theo dõi")

    def _run_loop(self) -> None:
        try:
            asyncio.run(self._async_poll())
        except Exception as exc:
            self.logs.write("ERROR", "WindowsListener", f"Lỗi vòng lặp WinRT: {exc}")
        finally:
            self._running = False
            if self.on_status_change:
                self.on_status_change("Đã dừng theo dõi")

    async def _async_poll(self) -> None:
        ok, msg = await self.check_permission_async()
        if self.on_status_change:
            self.on_status_change(msg)
        if not ok:
            self.logs.write("WARNING", "WindowsListener", msg)
            self._running = False
            return

        from winrt.windows.ui.notifications import NotificationKinds
        from winrt.windows.ui.notifications.management import UserNotificationListener

        listener = UserNotificationListener.current
        self.logs.write("INFO", "WindowsListener", "Bắt đầu theo dõi thông báo Zalo từ Windows Notification Center.")

        while not self._stop_event.is_set():
            try:
                notifications = await listener.get_notifications_async(NotificationKinds.TOAST)
                for notif in notifications:
                    nid = int(getattr(notif, "id", 0))
                    app_name = ""
                    try:
                        app_name = str(notif.app_info.display_info.display_name or "")
                    except Exception:
                        continue
                    if "zalo" not in app_name.lower():
                        continue
                    binding = notif.notification.visual.get_binding("ToastGeneric")
                    if not binding:
                        continue
                    elems = [str(el.text or "").strip() for el in binding.get_text_elements() if str(el.text or "").strip()]
                    if not elems:
                        continue
                    title = elems[0]
                    content = " ".join(elems[1:]) if len(elems) > 1 else elems[0]
                    fingerprint = notification_fingerprint(app_name, title, content)
                    if nid and self._seen_win_ids.get(nid) == fingerprint:
                        continue

                    status, voucher, _ = self.pipeline.process_incoming_notification(
                        source_app=app_name,
                        title=title,
                        content=content,
                        notification_key=f"{nid}:{fingerprint}",
                    )
                    if nid and status != "IGNORED_DISABLED":
                        self._seen_win_ids[nid] = fingerprint
                        self._seen_win_ids.move_to_end(nid)
                        if len(self._seen_win_ids) > 5000:
                            self._seen_win_ids.popitem(last=False)
                    # Chỉ ẩn thông báo gốc Zalo SAU KHI đã đọc xong dữ liệu và CHỈ cho nhóm đang theo dõi
                    if nid and status in ("PROCESSED", "IGNORED_NO_MATCH", "IGNORED_DUPLICATE"):
                        if self.pipeline.settings_repo.get("suppress_native_zalo_toast", False):
                            try:
                                listener.remove_notification(nid)
                            except Exception:
                                pass
                    if status == "PROCESSED" and voucher and self.on_voucher_found:
                        self.on_voucher_found(voucher)
            except Exception as exc:
                self.logs.write("ERROR", "WindowsListener", f"Lỗi đọc thông báo: {exc}")

            await asyncio.sleep(2.0)

    def inject_test_notification(self, group_title: str, message_text: str) -> tuple[str, VoucherItem | None, Any]:
        """Nhập thông báo mẫu thủ công để kiểm thử quy trình lọc (được gắn nhãn rõ là kiểm thử)."""
        self.logs.write("INFO", "TestSimulator", f"Kiểm thử thông báo mẫu cho nhóm '{group_title}'")
        status, voucher, res = self.pipeline.process_incoming_notification(
            source_app="Zalo (Mẫu kiểm thử)",
            title=group_title,
            content=message_text,
            notification_key=f"sample-{hash(group_title + message_text)}",
        )
        if status == "PROCESSED" and voucher and self.on_voucher_found:
            self.on_voucher_found(voucher)
        return status, voucher, res
