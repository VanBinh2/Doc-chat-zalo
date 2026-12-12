"""Kiểm tra môi trường hệ thống, sức khỏe dịch vụ và xuất báo cáo chẩn đoán an toàn (không chứa bí mật)."""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import socket
import struct
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.config.settings import APP_EDITION, APP_NAME, APP_VERSION, ensure_data_subdirectories, operating_mode_label
from app.models.entities import utc_now_iso
from app.services.ocr_service import OcrService
from app.services.security_service import SecurityService
from app.services.windows_listener import check_zalo_desktop_running

if TYPE_CHECKING:
    from app.services.app_context import AppContext


REQUIRED_PYTHON_MODULES = [
    ("PySide6", "PySide6"),
    ("keyring", "keyring"),
    ("PIL", "Pillow"),
    ("pytesseract", "pytesseract"),
    ("winotify", "winotify"),
    ("PyInstaller", "PyInstaller"),
    ("sqlite3", "sqlite3 (stdlib)"),
]

WINRT_PYTHON_MODULES = [
    ("winrt.windows.ui.notifications.management", "winrt-Windows.UI.Notifications.Management"),
    ("winrt.windows.ui.notifications", "winrt-Windows.UI.Notifications"),
    ("winrt.windows.applicationmodel", "winrt-Windows.ApplicationModel"),
    ("winrt.windows.foundation", "winrt-Windows.Foundation"),
    ("winrt.windows.foundation.collections", "winrt-Windows.Foundation.Collections"),
]


class EnvironmentService:
    """Cung cấp ảnh chụp trạng thái môi trường cho Setup Wizard, System Status và báo cáo chẩn đoán."""

    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx

    @staticmethod
    def check_internet(timeout: float = 2.5) -> tuple[bool, str]:
        try:
            with socket.create_connection(("generativelanguage.googleapis.com", 443), timeout=timeout):
                return True, "Có kết nối Internet tới Google APIs"
        except Exception as exc:
            return False, f"Không có kết nối Internet hoặc bị chặn cổng 443 ({exc})"

    @staticmethod
    def _has_module(mod: str) -> bool:
        try:
            return importlib.util.find_spec(mod) is not None
        except (ModuleNotFoundError, ValueError):
            return False

    @classmethod
    def check_python_dependencies(cls) -> dict[str, Any]:
        missing_core: list[str] = []
        installed_core: list[str] = []
        for mod, label in REQUIRED_PYTHON_MODULES:
            if cls._has_module(mod):
                installed_core.append(label)
            else:
                missing_core.append(label)

        missing_winrt: list[str] = []
        installed_winrt: list[str] = []
        for mod, label in WINRT_PYTHON_MODULES:
            if cls._has_module(mod):
                installed_winrt.append(label)
            else:
                missing_winrt.append(label)

        return {
            "core_ok": len(missing_core) == 0,
            "installed_core": installed_core,
            "missing_core": missing_core,
            "winrt_ok": len(missing_winrt) == 0,
            "installed_winrt": installed_winrt,
            "missing_winrt": missing_winrt,
        }

    def check_sqlite(self) -> tuple[bool, str]:
        try:
            with self.ctx.db.connection() as conn:
                res = conn.execute("PRAGMA integrity_check").fetchone()
                ok = res is not None and str(res[0]).lower() == "ok"
                groups_cnt = conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
                vouchers_cnt = conn.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0]
            return ok, f"SQLite OK ({groups_cnt} nhóm, {vouchers_cnt} voucher)"
        except Exception as exc:
            return False, f"Lỗi SQLite: {exc}"

    def collect_status_snapshot(self, check_network: bool = True) -> dict[str, Any]:
        settings = self.ctx.settings_repo.get_all()
        usage = self.ctx.usage_repo.get_today_usage()
        deps = self.check_python_dependencies()
        ocr = OcrService.get_detailed_status(custom_path=str(settings.get("tesseract_path") or ""))
        sqlite_ok, sqlite_msg = self.check_sqlite()
        zalo_ok, zalo_msg = check_zalo_desktop_running()
        inet_ok, inet_msg = self.check_internet() if check_network else (False, "Chưa kiểm tra mạng")

        recent_logs = self.ctx.log_repo.list_recent(limit=100)
        error_count = sum(1 for row in recent_logs if str(row.get("level", "")).upper() in ("ERROR", "WARNING"))

        has_gemini_key = self.ctx.security.has_gemini_key()
        fb_configured = bool(settings.get("firebase_project_id") and settings.get("firebase_web_api_key"))
        fb_signed_in = self.ctx.firebase.is_signed_in()
        mode = self.ctx.get_operating_mode()

        disk = shutil.disk_usage(self.ctx.data_dir)
        free_mb = round(disk.free / (1024 * 1024), 1)
        dirs = ensure_data_subdirectories(self.ctx.data_dir)

        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        arch_bits = struct.calcsize("P") * 8
        in_venv = sys.prefix != sys.base_prefix

        return {
            "checked_at": utc_now_iso(),
            "app": {
                "name": APP_NAME,
                "version": APP_VERSION,
                "edition": APP_EDITION,
                "operating_mode": mode,
                "operating_mode_label": operating_mode_label(mode),
                "setup_completed": bool(settings.get("setup_completed", False)),
            },
            "runtime": {
                "os": f"{platform.system()} {platform.release()}",
                "python_version": py_ver,
                "is_python_312": sys.version_info[:2] == (3, 12),
                "arch_bits": arch_bits,
                "in_venv": in_venv,
                "python_executable": sys.executable,
            },
            "dependencies": deps,
            "ocr": ocr,
            "sqlite": {"ok": sqlite_ok, "message": sqlite_msg, "path": str(self.ctx.db.db_path)},
            "listener": {
                "running": self.ctx.listener.is_running,
                "access_status": self.ctx.listener.last_access_status,
                "zalo_running": zalo_ok,
                "zalo_message": zalo_msg,
            },
            "gemini": {
                "enabled": bool(settings.get("ai_enabled", True)),
                "has_key": has_gemini_key,
                "key_masked": SecurityService.mask_secret(self.ctx.security.get_secret("gemini_api_key")),
                "model": str(settings.get("gemini_model") or ""),
                "used_today": int(usage.get("call_count", 0)),
                "daily_limit": int(settings.get("daily_ai_limit", 30)),
                "remaining_today": max(0, int(settings.get("daily_ai_limit", 30)) - int(usage.get("call_count", 0))),
                "last_status": str(settings.get("gemini_last_status") or "not_tested"),
                "last_latency_ms": int(settings.get("gemini_last_latency_ms") or 0),
                "last_error": str(settings.get("gemini_last_error") or ""),
            },
            "firebase": {
                "configured": fb_configured,
                "signed_in": fb_signed_in,
                "project_id": str(settings.get("firebase_project_id") or ""),
                "email_masked": self._mask_email(str(settings.get("firebase_email") or "")),
                "last_status": str(settings.get("firebase_last_status") or "not_tested"),
                "last_sync_at": str(settings.get("last_sync_at") or ""),
                "pending_queue": self.ctx.sync_queue_repo.pending_count(),
            },
            "network": {"ok": inet_ok, "message": inet_msg},
            "storage": {
                "data_dir": str(self.ctx.data_dir),
                "config_json": str(self.ctx.config_manager.config_path),
                "logs_dir": str(dirs["logs"]),
                "free_mb": free_mb,
            },
            "logs": {
                "recent_error_warning_count": error_count,
            },
        }

    def build_diagnostic_report(self) -> str:
        """Tạo báo cáo chẩn đoán JSON đã tự động loại bỏ hoàn toàn API key, token, mật khẩu và email đầy đủ."""
        snap = self.collect_status_snapshot(check_network=True)
        recent_logs = self.ctx.log_repo.list_recent(limit=25)
        secrets_to_mask = [
            self.ctx.security.get_secret("gemini_api_key"),
            self.ctx.security.get_secret("firebase_refresh_token"),
            self.ctx.security.get_secret("firebase_id_token"),
            str(self.ctx.settings_repo.get("firebase_web_api_key") or ""),
        ]
        safe_logs = [
            {
                "created_at": r.get("created_at"),
                "level": r.get("level"),
                "component": r.get("component"),
                "message": SecurityService.sanitize_log_text(str(r.get("message") or ""), secrets_to_mask),
            }
            for r in recent_logs
        ]
        report = {
            "report_type": "SmartVoucherAI_V6.1_DiagnosticReport",
            "sanitized": True,
            "snapshot": snap,
            "recent_logs": safe_logs,
        }
        raw = json.dumps(report, ensure_ascii=False, indent=2)
        return SecurityService.sanitize_log_text(raw, secrets_to_mask)

    @staticmethod
    def _mask_email(email: str) -> str:
        e = email.strip()
        if not e or "@" not in e:
            return "(chưa đăng nhập)"
        local, domain = e.split("@", 1)
        if len(local) <= 2:
            return f"**@{domain}"
        return f"{local[:2]}***@{domain}"
