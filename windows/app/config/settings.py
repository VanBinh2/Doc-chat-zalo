"""Cấu hình mặc định, ConfigManager và đường dẫn dữ liệu cho Smart Voucher AI V6.1."""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_NAME = "Smart Voucher AI"
APP_VERSION = "7.0.1"
APP_EDITION = "Full Edition"
APP_DISPLAY_TITLE = f"{APP_NAME} V7.0 – {APP_EDITION}"
GITHUB_REPO_SLUG = "VanBinh2/Doc-chat-zalo"

DEFAULT_DAILY_AI_LIMIT = 30
MAX_DAILY_AI_LIMIT = 100
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-lite"

OPERATING_MODES = ("offline", "gemini", "firebase", "full")

DEFAULT_CATEGORIES = [
    "Giày dép",
    "Chăm sóc tóc",
    "Quần áo",
    "Mỹ phẩm",
    "Điện tử",
    "Gia dụng",
    "Khác",
]

DEFAULT_PLATFORMS = [
    "Shopee",
    "Lazada",
    "Tiki",
    "TikTok Shop",
    "Sendo",
    "Website",
]

DEFAULT_KEYWORDS = [
    "giày",
    "dép",
    "sneaker",
    "sandal",
    "dầu gội",
    "chăm sóc tóc",
    "quần áo",
    "áo thun",
    "áo khoác",
    "quần jean",
]

DEFAULT_SETTINGS: dict[str, Any] = {
    "app_enabled": True,
    "setup_completed": False,
    "operating_mode": "offline",  # offline | gemini | firebase | full
    "language": "vi",
    "first_run_at": "",
    "ai_enabled": True,
    "gemini_model": DEFAULT_GEMINI_MODEL,
    "daily_ai_limit": DEFAULT_DAILY_AI_LIMIT,
    "gemini_max_tokens": 512,
    "gemini_temperature": 0.1,
    "gemini_timeout_seconds": 20,
    "gemini_last_status": "not_tested",
    "gemini_last_latency_ms": 0,
    "gemini_last_error": "",
    "theme_mode": "system",  # light | dark | system
    "notify_sound": True,
    "notify_dnd_enabled": False,
    "notify_dnd_start": "23:00",
    "notify_dnd_end": "07:00",
    "dedup_window_seconds": 3600,
    "auto_ocr_notification_images": False,
    "ocr_enabled": True,
    "tesseract_path": "",
    "save_ocr_original_image": False,
    "firebase_enabled": False,
    "firebase_project_id": "",
    "firebase_web_api_key": "",
    "firebase_app_id": "",
    "firebase_auth_domain": "",
    "firebase_email": "",
    "firebase_uid": "",
    "firebase_auto_sync": True,
    "firebase_sync_interval_minutes": 15,
    "firebase_last_status": "not_tested",
    "last_sync_at": "",
    "device_id": "",
    "device_name": platform.node() or "Windows-PC",
    "hide_native_zalo_hint": False,
    "suppress_native_zalo_toast": False,
    "retention_days": 90,
    # V7.0 Full Edition settings
    "ai_learning_enabled": True,
    "weight_brand": 0.30,
    "weight_category": 0.25,
    "weight_price": 0.25,
    "weight_feedback": 0.20,
    "price_drop_alert_percent": 10,
    "security_block_suspicious_links": True,
    "reminder_default_lead_minutes": 15,
    "github_repo": GITHUB_REPO_SLUG,
    "last_update_check_at": "",
    "latest_known_version": APP_VERSION,
}

# Các khóa tuyệt đối không bao giờ ghi ra config.json
FORBIDDEN_CONFIG_KEYS = frozenset({
    "api_key",
    "gemini_api_key",
    "password",
    "firebase_password",
    "refresh_token",
    "firebase_refresh_token",
    "id_token",
    "firebase_id_token",
})


def get_base_dir() -> Path:
    """Trả về thư mục gốc của phần windows/ (hỗ trợ cả bản đóng gói PyInstaller)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]


def get_data_dir(custom_dir: Path | None = None) -> Path:
    """Xác định thư mục lưu dữ liệu cục bộ, ưu tiên biến môi trường hoặc LOCALAPPDATA trên Windows."""
    if custom_dir is not None:
        custom_dir.mkdir(parents=True, exist_ok=True)
        return custom_dir
    env_dir = os.environ.get("SMART_VOUCHER_DATA_DIR")
    if env_dir:
        p = Path(env_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            p = Path(local_app) / "SmartVoucherAI"
            p.mkdir(parents=True, exist_ok=True)
            return p
    p = get_base_dir() / "data"
    p.mkdir(parents=True, exist_ok=True)
    return p


def ensure_data_subdirectories(data_dir: Path) -> dict[str, Path]:
    """Đảm bảo đủ cây thư mục chuẩn V6.1: database/, logs/, cache/, backups/."""
    dirs = {
        "root": data_dir,
        "database": data_dir / "database",
        "logs": data_dir / "logs",
        "cache": data_dir / "cache",
        "backups": data_dir / "backups",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def ensure_device_id(settings: dict[str, Any]) -> str:
    """Đảm bảo mỗi thiết bị có một mã định danh duy nhất không chứa thông tin nhạy cảm."""
    dev_id = str(settings.get("device_id") or "").strip()
    if not dev_id:
        dev_id = f"win-{uuid.uuid4().hex[:12]}"
        settings["device_id"] = dev_id
    return dev_id


def compute_operating_mode(
    has_gemini_key: bool,
    ai_enabled: bool,
    firebase_configured: bool,
    firebase_signed_in: bool,
) -> str:
    """Xác định chế độ hoạt động hiện tại: offline | gemini | firebase | full."""
    gemini_on = bool(ai_enabled and has_gemini_key)
    firebase_on = bool(firebase_configured and firebase_signed_in)
    if gemini_on and firebase_on:
        return "full"
    if gemini_on:
        return "gemini"
    if firebase_on:
        return "firebase"
    return "offline"


def operating_mode_label(mode: str) -> str:
    labels = {
        "offline": "Offline Mode (Không cần Internet, Gemini hay Firebase)",
        "gemini": "Gemini Mode (Offline + Phân tích thông minh Gemini)",
        "firebase": "Firebase Mode (Offline + Đồng bộ đa thiết bị Spark)",
        "full": "Full Mode (Offline + Gemini AI + Firebase Sync)",
    }
    return labels.get(mode, labels["offline"])


class ConfigManager:
    """Quản lý tệp config.json chuẩn hóa tại %LOCALAPPDATA%\\SmartVoucherAI\\config.json (KHÔNG chứa secrets)."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.dirs = ensure_data_subdirectories(data_dir)
        self.config_path = self.data_dir / "config.json"

    def default_document(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        return {
            "app": {
                "version": APP_VERSION,
                "edition": APP_EDITION,
                "mode": "offline",
                "setupCompleted": False,
                "language": "vi",
                "theme": "system",
                "firstRunAt": now,
            },
            "gemini": {
                "enabled": True,
                "model": DEFAULT_GEMINI_MODEL,
                "dailyLimit": DEFAULT_DAILY_AI_LIMIT,
                "maxTokens": 512,
                "temperature": 0.1,
                "timeoutSeconds": 20,
                "lastTestStatus": "not_tested",
                "lastLatencyMs": 0,
            },
            "firebase": {
                "enabled": False,
                "projectId": "",
                "webApiKey": "",
                "appId": "",
                "authDomain": "",
                "email": "",
                "deviceName": platform.node() or "Windows-PC",
                "autoSync": True,
                "syncIntervalMinutes": 15,
                "lastSyncAt": "",
            },
            "ocr": {
                "enabled": True,
                "tesseractPath": "",
                "languages": ["vie", "eng"],
            },
        }

    def load(self) -> dict[str, Any]:
        doc = self.default_document()
        if not self.config_path.exists():
            self.save(doc)
            return doc
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for section in ("app", "gemini", "firebase", "ocr"):
                    if isinstance(raw.get(section), dict):
                        doc[section].update(raw[section])
                # Đảm bảo cập nhật version nếu nâng cấp từ bản cũ hơn
                doc["app"]["version"] = APP_VERSION
                doc["app"]["edition"] = APP_EDITION
                return doc
        except Exception:
            # Sao lưu file lỗi rồi tái tạo mặc định để app luôn khởi động được
            bad_backup = self.dirs["backups"] / f"corrupt_config_{int(datetime.now().timestamp())}.json"
            try:
                shutil.copy2(self.config_path, bad_backup)
            except Exception:
                pass
        self.save(doc)
        return doc

    def save(self, doc: dict[str, Any]) -> None:
        cleaned = self._strip_forbidden(doc)
        tmp = self.config_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.config_path)

    def sync_from_settings(
        self,
        settings: dict[str, Any],
        has_gemini_key: bool = False,
        firebase_signed_in: bool = False,
    ) -> dict[str, Any]:
        doc = self.load()
        fb_configured = bool(
            str(settings.get("firebase_project_id") or "").strip()
            and str(settings.get("firebase_web_api_key") or "").strip()
        )
        mode = compute_operating_mode(
            has_gemini_key=has_gemini_key,
            ai_enabled=bool(settings.get("ai_enabled", True)),
            firebase_configured=fb_configured,
            firebase_signed_in=firebase_signed_in,
        )
        doc["app"]["version"] = APP_VERSION
        doc["app"]["edition"] = APP_EDITION
        doc["app"]["mode"] = mode
        doc["app"]["setupCompleted"] = bool(settings.get("setup_completed", False))
        doc["app"]["language"] = str(settings.get("language") or "vi")
        doc["app"]["theme"] = str(settings.get("theme_mode") or "system")
        if settings.get("first_run_at"):
            doc["app"]["firstRunAt"] = str(settings["first_run_at"])

        doc["gemini"]["enabled"] = bool(settings.get("ai_enabled", True))
        doc["gemini"]["model"] = str(settings.get("gemini_model") or DEFAULT_GEMINI_MODEL)
        doc["gemini"]["dailyLimit"] = int(settings.get("daily_ai_limit") or DEFAULT_DAILY_AI_LIMIT)
        doc["gemini"]["maxTokens"] = int(settings.get("gemini_max_tokens") or 512)
        doc["gemini"]["temperature"] = float(settings.get("gemini_temperature") or 0.1)
        doc["gemini"]["timeoutSeconds"] = int(settings.get("gemini_timeout_seconds") or 20)
        doc["gemini"]["lastTestStatus"] = str(settings.get("gemini_last_status") or "not_tested")
        doc["gemini"]["lastLatencyMs"] = int(settings.get("gemini_last_latency_ms") or 0)

        doc["firebase"]["enabled"] = bool(settings.get("firebase_enabled", False))
        doc["firebase"]["projectId"] = str(settings.get("firebase_project_id") or "")
        doc["firebase"]["webApiKey"] = str(settings.get("firebase_web_api_key") or "")
        doc["firebase"]["appId"] = str(settings.get("firebase_app_id") or "")
        doc["firebase"]["authDomain"] = str(settings.get("firebase_auth_domain") or "")
        doc["firebase"]["email"] = str(settings.get("firebase_email") or "")
        doc["firebase"]["deviceName"] = str(settings.get("device_name") or platform.node() or "Windows-PC")
        doc["firebase"]["autoSync"] = bool(settings.get("firebase_auto_sync", True))
        doc["firebase"]["syncIntervalMinutes"] = int(settings.get("firebase_sync_interval_minutes") or 15)
        doc["firebase"]["lastSyncAt"] = str(settings.get("last_sync_at") or "")

        doc["ocr"]["enabled"] = bool(settings.get("ocr_enabled", True))
        doc["ocr"]["tesseractPath"] = str(settings.get("tesseract_path") or "")

        self.save(doc)
        return doc

    def reset_defaults(self) -> dict[str, Any]:
        if self.config_path.exists():
            backup = self.dirs["backups"] / f"config_backup_{int(datetime.now().timestamp())}.json"
            try:
                shutil.copy2(self.config_path, backup)
            except Exception:
                pass
        doc = self.default_document()
        self.save(doc)
        return doc

    @classmethod
    def _strip_forbidden(cls, node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: cls._strip_forbidden(v)
                for k, v in node.items()
                if str(k).lower() not in FORBIDDEN_CONFIG_KEYS
            }
        if isinstance(node, list):
            return [cls._strip_forbidden(x) for x in node]
        return node


def load_example_config() -> dict[str, Any]:
    """Đọc tệp cấu hình mẫu không chứa thông tin bí mật."""
    example_path = get_base_dir() / "config.example.json"
    if example_path.exists():
        try:
            return json.loads(example_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "app": {"version": APP_VERSION, "mode": "offline", "setupCompleted": False},
        "gemini": {"enabled": True, "model": DEFAULT_GEMINI_MODEL, "dailyLimit": DEFAULT_DAILY_AI_LIMIT},
        "firebase": {"enabled": False},
        "ocr": {"enabled": True, "tesseractPath": "", "languages": ["vie", "eng"]},
        "defaults": {
            "needs": "Giày sneaker nam dưới 1 triệu đồng, dầu gội Clear dưới 150 nghìn đồng, áo thun nam giảm giá từ 30%",
            "keywords": DEFAULT_KEYWORDS,
        },
    }
