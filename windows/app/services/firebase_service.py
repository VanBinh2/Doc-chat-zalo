"""Dịch vụ xác thực Firebase Auth REST và đồng bộ Cloud Firestore (gói Spark miễn phí)."""

from __future__ import annotations

import json
import platform
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.config.settings import APP_VERSION, ensure_device_id
from app.models.entities import (
    BudgetEntry,
    PriceHistoryEntry,
    ReminderItem,
    ShoppingPreference,
    VoucherItem,
    WishlistItem,
    ZaloGroup,
    utc_now_iso,
)
from app.repositories.repositories import (
    GroupRepository,
    LogRepository,
    PreferenceRepository,
    SettingsRepository,
    SyncQueueRepository,
    UsageRepository,
    VoucherRepository,
)
from app.repositories.v7_repositories import (
    BudgetRepository,
    PriceHistoryRepository,
    ReminderRepository,
    TombstoneRepository,
    WishlistRepository,
)
from app.services.security_service import SecurityService

AUTH_BASE = "https://identitytoolkit.googleapis.com/v1/accounts"
TOKEN_URL = "https://securetoken.googleapis.com/v1/token"

AUTH_ERROR_MAP = {
    "INVALID_LOGIN_CREDENTIALS": "Email hoặc mật khẩu không đúng.",
    "INVALID_PASSWORD": "Mật khẩu không đúng.",
    "EMAIL_NOT_FOUND": "Tài khoản email chưa được đăng ký trên dự án Firebase này.",
    "USER_DISABLED": "Tài khoản này đã bị vô hiệu hóa trong Firebase Auth.",
    "EMAIL_EXISTS": "Email này đã được đăng ký trước đó. Hãy chọn Đăng nhập.",
    "WEAK_PASSWORD": "Mật khẩu phải có ít nhất 6 ký tự.",
    "INVALID_EMAIL": "Địa chỉ email không đúng định dạng.",
    "TOO_MANY_ATTEMPTS_TRY_LATER": "Thử đăng nhập quá nhiều lần. Vui lòng đợi vài phút rồi thử lại.",
    "OPERATION_NOT_ALLOWED": "Chưa bật phương thức Email/Password trong Firebase Authentication -> Sign-in method.",
    "API_KEY_INVALID": "Firebase Web API Key không hợp lệ.",
}


class FirebaseError(Exception):
    def __init__(self, message: str, category: str = "FIREBASE_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.category = category


def parse_firebase_config_input(raw_text: str) -> dict[str, str]:
    """Phân tích an toàn đoạn JSON hoặc `const firebaseConfig = { ... };` KHÔNG dùng eval/exec."""
    text = (raw_text or "").strip()
    if not text:
        raise FirebaseError("Nội dung cấu hình trống.", category="CONFIG_ERROR")

    # Loại bỏ chú thích JS một dòng và nhiều dòng (trừ // bên trong URL https://)
    cleaned = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"(^|[\s;])//[^\n\r]*", r"\1", cleaned)

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise FirebaseError("Không tìm thấy khối {...} chứa firebaseConfig.", category="CONFIG_ERROR")

    block = cleaned[start : end + 1]
    parsed: dict[str, Any] = {}
    try:
        parsed = json.loads(block)
    except Exception:
        # Chuyển cú pháp JS object literal sang JSON an toàn
        js_to_json = re.sub(r"([{\[,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', block)
        js_to_json = re.sub(r"'([^'\\]*(?:\\.[^'\\]*)*)'", lambda m: json.dumps(m.group(1)), js_to_json)
        js_to_json = re.sub(r",\s*([}\]])", r"\1", js_to_json)
        try:
            parsed = json.loads(js_to_json)
        except Exception:
            # Dự phòng trích xuất trực tiếp bằng regex từng khóa chuẩn
            for key in ("apiKey", "authDomain", "projectId", "storageBucket", "appId", "firebase_web_api_key", "firebase_project_id"):
                m = re.search(rf"""(?:["']?{key}["']?\s*:\s*["']([^"']+)["'])""", block)
                if m:
                    parsed[key] = m.group(1).strip()

    project_id = str(parsed.get("projectId") or parsed.get("firebase_project_id") or "").strip()
    web_api_key = str(parsed.get("apiKey") or parsed.get("firebase_web_api_key") or "").strip()
    app_id = str(parsed.get("appId") or parsed.get("firebase_app_id") or "").strip()
    auth_domain = str(parsed.get("authDomain") or parsed.get("firebase_auth_domain") or "").strip()

    if not project_id and not web_api_key:
        raise FirebaseError(
            "Không đọc được projectId hoặc apiKey từ đoạn cấu hình đã dán.",
            category="CONFIG_ERROR",
        )
    if project_id and not auth_domain:
        auth_domain = f"{project_id}.firebaseapp.com"

    return {
        "firebase_project_id": project_id,
        "firebase_web_api_key": web_api_key,
        "firebase_app_id": app_id,
        "firebase_auth_domain": auth_domain,
    }


def _to_firestore_value(val: Any) -> dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_firestore_value(x) for x in val]}}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {str(k): _to_firestore_value(v) for k, v in val.items()}}}
    return {"stringValue": str(val)}


def _from_firestore_value(node: dict[str, Any]) -> Any:
    if "nullValue" in node:
        return None
    if "booleanValue" in node:
        return bool(node["booleanValue"])
    if "integerValue" in node:
        return int(node["integerValue"])
    if "doubleValue" in node:
        return float(node["doubleValue"])
    if "stringValue" in node:
        return str(node["stringValue"])
    if "timestampValue" in node:
        return str(node["timestampValue"])
    if "arrayValue" in node:
        return [_from_firestore_value(x) for x in (node["arrayValue"].get("values") or [])]
    if "mapValue" in node:
        fields = node["mapValue"].get("fields") or {}
        return {k: _from_firestore_value(v) for k, v in fields.items()}
    return None


def _doc_to_dict(doc: dict[str, Any]) -> dict[str, Any]:
    fields = doc.get("fields") or {}
    return {k: _from_firestore_value(v) for k, v in fields.items()}


def _dict_to_doc(data: dict[str, Any]) -> dict[str, Any]:
    return {"fields": {str(k): _to_firestore_value(v) for k, v in data.items()}}


class FirebaseService:
    """Đồng bộ hai chiều với Firebase Spark miễn phí, hàng đợi Offline, làm mới ID Token và không lưu mật khẩu thuần."""

    MAX_QUEUE_RETRIES = 5

    def __init__(
        self,
        settings_repo: SettingsRepository,
        group_repo: GroupRepository,
        pref_repo: PreferenceRepository,
        voucher_repo: VoucherRepository,
        usage_repo: UsageRepository,
        sync_queue_repo: SyncQueueRepository,
        security: SecurityService,
        log_repo: LogRepository | None = None,
        tombstone_repo: TombstoneRepository | None = None,
        price_repo: PriceHistoryRepository | None = None,
        wishlist_repo: WishlistRepository | None = None,
        reminder_repo: ReminderRepository | None = None,
        budget_repo: BudgetRepository | None = None,
    ) -> None:
        self.settings_repo = settings_repo
        self.group_repo = group_repo
        self.pref_repo = pref_repo
        self.voucher_repo = voucher_repo
        self.usage_repo = usage_repo
        self.sync_queue_repo = sync_queue_repo
        self.security = security
        self.log_repo = log_repo
        self.tombstone_repo = tombstone_repo
        self.price_repo = price_repo
        self.wishlist_repo = wishlist_repo
        self.reminder_repo = reminder_repo
        self.budget_repo = budget_repo
        self._cached_id_token = ""
        self._token_expires_at = 0.0
        # Bảo đảm không bao giờ giữ mật khẩu Firebase tồn đọng từ phiên bản cũ
        if self.security.get_secret("firebase_password"):
            self.security.delete_secret("firebase_password")

    def _map_auth_error(self, raw_msg: str, http_code: int) -> tuple[str, str]:
        upper = raw_msg.upper()
        for code, friendly in AUTH_ERROR_MAP.items():
            if code in upper:
                return friendly, "AUTH_ERROR"
        if http_code == 403 and "PERMISSION_DENIED" in upper:
            return "Firestore Security Rules từ chối truy cập (PERMISSION_DENIED). Hãy kiểm tra firestore.rules.", "RULES_ERROR"
        if http_code == 401 or "UNAUTHENTICATED" in upper:
            return "Phiên đăng nhập Firebase không hợp lệ hoặc đã hết hạn.", "AUTH_ERROR"
        if http_code == 404:
            return "Không tìm thấy tài nguyên Firestore hoặc Project chưa tạo Cloud Firestore.", "NOT_FOUND"
        return f"Firebase HTTP {http_code}: {raw_msg}", "FIREBASE_ERROR"

    def _http(
        self,
        url: str,
        payload: dict[str, Any] | None = None,
        method: str = "GET",
        bearer_token: str | None = None,
        form_encoded: bool = False,
    ) -> dict[str, Any]:
        headers: dict[str, str] = {}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        body: bytes | None = None
        if payload is not None:
            if form_encoded:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                body = urllib.parse.urlencode(payload).encode("utf-8")
            else:
                headers["Content-Type"] = "application/json"
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            try:
                err_msg = json.loads(err_body).get("error", {}).get("message") or err_body
            except Exception:
                err_msg = err_body or f"HTTP {exc.code}"
            friendly, cat = self._map_auth_error(str(err_msg), exc.code)
            raise FirebaseError(friendly, category=cat) from exc
        except urllib.error.URLError as exc:
            raise FirebaseError(f"Mất kết nối mạng tới Firebase: {exc.reason}", category="NETWORK_ERROR") from exc
        except TimeoutError as exc:
            raise FirebaseError("Hết thời gian chờ kết nối Firebase.", category="NETWORK_ERROR") from exc

    def _get_project_and_key(self) -> tuple[str, str]:
        s = self.settings_repo.get_all()
        project = str(s.get("firebase_project_id") or "").strip()
        api_key = str(s.get("firebase_web_api_key") or "").strip()
        if not project or not api_key:
            raise FirebaseError("Chưa cấu hình Project ID hoặc Web API Key của Firebase.", category="CONFIG_ERROR")
        if not re.fullmatch(r"[a-z0-9-]+", project):
            raise FirebaseError("Firebase Project ID không hợp lệ (chỉ gồm chữ thường, số và dấu gạch ngang).", category="CONFIG_ERROR")
        return project, api_key

    def validate_config(
        self,
        project_id: str | None = None,
        web_api_key: str | None = None,
        app_id: str | None = None,
        auth_domain: str | None = None,
    ) -> tuple[bool, str]:
        s = self.settings_repo.get_all()
        pid = str(project_id if project_id is not None else s.get("firebase_project_id") or "").strip()
        wkey = str(web_api_key if web_api_key is not None else s.get("firebase_web_api_key") or "").strip()
        aid = str(app_id if app_id is not None else s.get("firebase_app_id") or "").strip()
        adom = str(auth_domain if auth_domain is not None else s.get("firebase_auth_domain") or "").strip()
        if not pid:
            return False, "Thiếu Firebase Project ID."
        if not re.fullmatch(r"[a-z0-9-]+", pid):
            return False, "Project ID không đúng định dạng (chỉ gồm chữ thường a-z, số 0-9 và '-')."
        if not wkey or len(wkey) < 20:
            return False, "Firebase Web API Key chưa hợp lệ (thường bắt đầu bằng AIza...)."
        if aid and ":" not in aid:
            return False, "App ID không đúng định dạng Firebase (ví dụ: 1:123456789:web:abcdef)."
        if adom and "." not in adom:
            return False, "Auth Domain không đúng định dạng (ví dụ: project-id.firebaseapp.com)."
        return True, f"Cấu hình Firebase hợp lệ cho dự án '{pid}'."

    def sign_up(self, email: str, password: str) -> dict[str, Any]:
        _, api_key = self._get_project_and_key()
        resp = self._http(
            f"{AUTH_BASE}:signUp?key={api_key}",
            {"email": email.strip(), "password": password, "returnSecureToken": True},
            method="POST",
        )
        self._store_auth_session(email.strip(), resp)
        return resp

    def sign_in(self, email: str, password: str) -> dict[str, Any]:
        _, api_key = self._get_project_and_key()
        resp = self._http(
            f"{AUTH_BASE}:signInWithPassword?key={api_key}",
            {"email": email.strip(), "password": password, "returnSecureToken": True},
            method="POST",
        )
        self._store_auth_session(email.strip(), resp)
        return resp

    def send_password_reset(self, email: str) -> None:
        _, api_key = self._get_project_and_key()
        self._http(
            f"{AUTH_BASE}:sendOobCode?key={api_key}",
            {"requestType": "PASSWORD_RESET", "email": email.strip()},
            method="POST",
        )

    def sign_out(self) -> None:
        self._cached_id_token = ""
        self._token_expires_at = 0.0
        self.security.delete_secret("firebase_password")
        self.security.delete_secret("firebase_refresh_token")
        self.security.delete_secret("firebase_id_token")
        self.settings_repo.set_many({
            "firebase_uid": "",
            "firebase_enabled": False,
            "firebase_last_status": "signed_out",
        })

    def clear_local_config(self) -> None:
        """Xóa cấu hình Firebase và phiên đăng nhập khỏi thiết bị hiện tại (không xóa dữ liệu voucher cục bộ)."""
        self.sign_out()
        self.settings_repo.set_many({
            "firebase_project_id": "",
            "firebase_web_api_key": "",
            "firebase_app_id": "",
            "firebase_auth_domain": "",
            "firebase_email": "",
            "firebase_last_status": "not_configured",
            "last_sync_at": "",
        })

    def _store_auth_session(self, email: str, resp: dict[str, Any]) -> None:
        """Chỉ lưu refresh_token & id_token trong vault; KHÔNG bao giờ lưu mật khẩu Firebase sau đăng nhập."""
        uid = str(resp.get("localId") or "")
        id_token = str(resp.get("idToken") or "")
        refresh_token = str(resp.get("refreshToken") or "")
        expires_in = int(resp.get("expiresIn") or 3600)
        self._cached_id_token = id_token
        self._token_expires_at = time.time() + max(60, expires_in - 120)
        # Xóa mật khẩu cũ nếu có, chỉ lưu token
        self.security.delete_secret("firebase_password")
        if refresh_token:
            self.security.set_secret("firebase_refresh_token", refresh_token)
        if id_token:
            self.security.set_secret("firebase_id_token", id_token)
        self.settings_repo.set_many(
            {
                "firebase_email": email,
                "firebase_uid": uid,
                "firebase_enabled": True,
                "firebase_last_status": "signed_in",
            }
        )

    def is_signed_in(self) -> bool:
        s = self.settings_repo.get_all()
        return bool(
            s.get("firebase_enabled")
            and str(s.get("firebase_uid") or "").strip()
            and self.security.has_firebase_session()
        )

    def ensure_session(self) -> tuple[str, str, str]:
        """Trả về `(project_id, uid, valid_id_token)` bằng cách làm mới refresh_token (không dùng mật khẩu lưu trữ)."""
        project, api_key = self._get_project_and_key()
        uid = str(self.settings_repo.get("firebase_uid") or "")
        if self._cached_id_token and time.time() < self._token_expires_at and uid:
            return project, uid, self._cached_id_token

        refresh_token = self.security.get_secret("firebase_refresh_token")
        if not refresh_token:
            raise FirebaseError(
                "Phiên đăng nhập Firebase không khả dụng hoặc đã đăng xuất. Vui lòng đăng nhập lại bằng Email/Mật khẩu.",
                category="AUTH_ERROR",
            )
        try:
            tok = self._http(
                f"{TOKEN_URL}?key={api_key}",
                {"grant_type": "refresh_token", "refresh_token": refresh_token},
                method="POST",
                form_encoded=True,
            )
            self._cached_id_token = str(tok["id_token"])
            self._token_expires_at = time.time() + max(60, int(tok.get("expires_in", 3600)) - 120)
            uid = str(tok.get("user_id") or uid)
            if tok.get("refresh_token"):
                self.security.set_secret("firebase_refresh_token", str(tok["refresh_token"]))
            self.security.set_secret("firebase_id_token", self._cached_id_token)
            self.settings_repo.set_many({"firebase_uid": uid, "firebase_enabled": True})
            return project, uid, self._cached_id_token
        except FirebaseError as exc:
            if exc.category == "NETWORK_ERROR":
                raise
            raise FirebaseError(
                f"Phiên đăng nhập Firebase đã hết hạn ({exc.message}). Vui lòng đăng nhập lại.",
                category="AUTH_ERROR",
            ) from exc

    def test_firestore_connection(self) -> dict[str, Any]:
        """Kiểm tra toàn diện Firestore: ghi doc thử -> đọc lại -> xóa doc thử, phân biệt rõ lỗi cấu hình / auth / rules / mạng."""
        t0 = time.perf_counter()
        ok_cfg, cfg_msg = self.validate_config()
        if not ok_cfg:
            self.settings_repo.set_many({"firebase_last_status": "config_error"})
            return {"ok": False, "category": "CONFIG_ERROR", "message": cfg_msg, "latency_ms": 0}

        try:
            project, uid, token = self.ensure_session()
            base = self._user_base_url(project, uid)
            probe_url = f"{base}/devices/_conn_test"
            probe_payload = {
                "deviceId": "_conn_test",
                "deviceName": "ConnectionTestProbe",
                "platform": "Windows",
                "appVersion": APP_VERSION,
                "lastSeenAt": utc_now_iso(),
            }
            # 1. Ghi document thử nghiệm
            self._upsert_doc(probe_url, probe_payload, token)
            # 2. Đọc lại document thử nghiệm
            read_doc = self._http(probe_url, method="GET", bearer_token=token)
            parsed = _doc_to_dict(read_doc)
            if parsed.get("deviceId") != "_conn_test":
                raise FirebaseError("Dữ liệu đọc lại từ Firestore không khớp.", category="FIRESTORE_ERROR")
            # 3. Xóa document thử nghiệm để giữ sạch dữ liệu
            self._http(probe_url, method="DELETE", bearer_token=token)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            self.settings_repo.set_many({"firebase_last_status": "firestore_ok"})
            return {
                "ok": True,
                "category": "OK",
                "message": f"Kết nối Firestore thành công cho UID {uid[:8]}... ({latency_ms} ms; ghi/đọc/xóa đạt).",
                "latency_ms": latency_ms,
                "project_id": project,
                "uid": uid,
            }
        except FirebaseError as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            self.settings_repo.set_many({"firebase_last_status": exc.category.lower()})
            return {
                "ok": False,
                "category": exc.category,
                "message": exc.message,
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            self.settings_repo.set_many({"firebase_last_status": "error"})
            return {
                "ok": False,
                "category": "UNEXPECTED_ERROR",
                "message": f"Lỗi kiểm tra Firestore: {exc}",
                "latency_ms": latency_ms,
            }

    def _user_base_url(self, project: str, uid: str) -> str:
        return f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/users/{uid}"

    def _upsert_doc(self, doc_url: str, data: dict[str, Any], token: str) -> None:
        self._http(doc_url, _dict_to_doc(data), method="PATCH", bearer_token=token)

    def _list_collection(self, col_url: str, token: str, page_size: int = 100) -> list[tuple[str, dict[str, Any]]]:
        items: list[tuple[str, dict[str, Any]]] = []
        page_token = ""
        while True:
            q = f"{col_url}?pageSize={page_size}" + (f"&pageToken={urllib.parse.quote(page_token)}" if page_token else "")
            try:
                resp = self._http(q, method="GET", bearer_token=token)
            except FirebaseError as exc:
                if exc.category == "NOT_FOUND" or "404" in str(exc):
                    break
                raise
            for doc in resp.get("documents") or []:
                doc_id = str(doc.get("name", "")).rsplit("/", 1)[-1]
                items.append((doc_id, _doc_to_dict(doc)))
            page_token = str(resp.get("nextPageToken") or "")
            if not page_token:
                break
        return items

    def register_device(self) -> None:
        project, uid, token = self.ensure_session()
        settings = self.settings_repo.get_all()
        dev_id = ensure_device_id(settings)
        self.settings_repo.set_many({"device_id": dev_id})
        base = self._user_base_url(project, uid)
        self._upsert_doc(
            f"{base}/devices/{dev_id}",
            {
                "deviceId": dev_id,
                "deviceName": settings.get("device_name") or platform.node() or "Windows",
                "platform": "Windows",
                "appVersion": APP_VERSION,
                "lastSeenAt": utc_now_iso(),
            },
            token,
        )

    def flush_sync_queue(self) -> tuple[int, int]:
        """Đẩy toàn bộ hàng đợi Offline lên Firestore khi có mạng (có giới hạn số lần thử lại)."""
        pending = self.sync_queue_repo.list_pending(limit=100, max_attempts=self.MAX_QUEUE_RETRIES)
        if not pending:
            return 0, 0
        project, uid, token = self.ensure_session()
        base = self._user_base_url(project, uid)
        ok_count = 0
        fail_count = 0
        for item in pending:
            try:
                etype = item["entity_type"]
                eid = item["entity_id"]
                op = item["operation"]
                payload = json.loads(item["payload_json"])
                doc_url = f"{base}/{etype}/{eid}"
                if op == "DELETE":
                    try:
                        self._http(doc_url, method="DELETE", bearer_token=token)
                    except FirebaseError as exc:
                        if exc.category != "NOT_FOUND" and "404" not in str(exc):
                            raise
                    if self.tombstone_repo is not None:
                        del_at = str(payload.get("deleted_at") or utc_now_iso())
                        self._upsert_doc(
                            f"{base}/tombstones/{etype}__{eid}",
                            {"entity_type": etype, "entity_id": eid, "deleted_at": del_at, "deleted": True},
                            token,
                        )
                        self.tombstone_repo.mark_synced(etype, eid)
                else:
                    self._upsert_doc(doc_url, payload, token)
                self.sync_queue_repo.mark_done(item["id"])
                ok_count += 1
            except Exception as exc:
                self.sync_queue_repo.mark_failed(item["id"], str(exc))
                fail_count += 1
        return ok_count, fail_count

    def _sync_tombstones(self, base: str, token: str) -> dict[str, dict[str, str]]:
        """Đồng bộ dấu vết xóa (Tombstones) hai chiều để bản ghi đã xóa không xuất hiện lại."""
        deleted_by_type: dict[str, dict[str, str]] = {}
        if self.tombstone_repo is None:
            return deleted_by_type

        for tb in self.tombstone_repo.list_all():
            etype = str(tb["entity_type"])
            eid = str(tb["entity_id"])
            del_at = str(tb["deleted_at"])
            deleted_by_type.setdefault(etype, {})[eid] = del_at
            if not tb.get("synced"):
                try:
                    self._http(f"{base}/{etype}/{eid}", method="DELETE", bearer_token=token)
                except FirebaseError as exc:
                    if exc.category != "NOT_FOUND" and "404" not in str(exc):
                        raise
                self._upsert_doc(
                    f"{base}/tombstones/{etype}__{eid}",
                    {"entity_type": etype, "entity_id": eid, "deleted_at": del_at, "deleted": True},
                    token,
                )
                self.tombstone_repo.mark_synced(etype, eid)

        for _, rt in self._list_collection(f"{base}/tombstones", token):
            etype = str(rt.get("entity_type") or "")
            eid = str(rt.get("entity_id") or "")
            del_at = str(rt.get("deleted_at") or "")
            if not etype or not eid:
                continue
            prev = deleted_by_type.setdefault(etype, {}).get(eid, "")
            if del_at > prev:
                deleted_by_type[etype][eid] = del_at
                self.tombstone_repo.record_delete(etype, eid)
                self.tombstone_repo.mark_synced(etype, eid)
        return deleted_by_type

    @staticmethod
    def _is_tombstoned(deleted_map: dict[str, str], eid: str, updated_at: str) -> bool:
        del_at = deleted_map.get(eid)
        return bool(del_at and del_at >= (updated_at or ""))

    def sync_all(self) -> dict[str, Any]:
        """Đồng bộ hai chiều thông minh toàn bộ dữ liệu V7.0 kèm Tombstone chống hồi sinh bản ghi đã xóa."""
        project, uid, token = self.ensure_session()
        base = self._user_base_url(project, uid)

        # 0. Hồ sơ gốc users/{uid}
        settings = self.settings_repo.get_all()
        self._upsert_doc(
            base,
            {
                "email": settings.get("firebase_email", ""),
                "updatedAt": utc_now_iso(),
                "edition": "Full Edition",
                "appVersion": APP_VERSION,
            },
            token,
        )
        self.register_device()

        # 1. Đẩy hàng đợi cục bộ & đồng bộ Tombstones
        q_ok, q_fail = self.flush_sync_queue()
        deleted_by_type = self._sync_tombstones(base, token)

        # 2. Đồng bộ nhóm (last-write-wins + tôn trọng tombstone)
        del_groups = deleted_by_type.get("groups", {})
        remote_groups = {doc_id: data for doc_id, data in self._list_collection(f"{base}/groups", token)}
        local_groups = {g.id: g for g in self.group_repo.list_all()}
        for gid, g in local_groups.items():
            if self._is_tombstoned(del_groups, gid, g.updated_at):
                self.group_repo.delete(gid)
                continue
            rg = remote_groups.get(gid)
            if not rg or g.updated_at >= str(rg.get("updated_at") or ""):
                self._upsert_doc(f"{base}/groups/{gid}", g.to_dict(), token)
        for gid, rg in remote_groups.items():
            r_upd = str(rg.get("updated_at") or "")
            if self._is_tombstoned(del_groups, gid, r_upd):
                continue
            lg = local_groups.get(gid)
            if not lg or r_upd > lg.updated_at:
                self.group_repo.upsert(ZaloGroup.from_dict({**rg, "id": gid}))

        # 3. Đồng bộ nhu cầu mua sắm
        del_prefs = deleted_by_type.get("preferences", {})
        remote_prefs = {doc_id: data for doc_id, data in self._list_collection(f"{base}/preferences", token)}
        local_prefs = {p.id: p for p in self.pref_repo.list_all()}
        for pid, p in local_prefs.items():
            if self._is_tombstoned(del_prefs, pid, p.updated_at):
                self.pref_repo.delete(pid)
                continue
            rp = remote_prefs.get(pid)
            if not rp or p.updated_at >= str(rp.get("updated_at") or ""):
                self._upsert_doc(f"{base}/preferences/{pid}", p.to_dict(), token)
        for pid, rp in remote_prefs.items():
            r_upd = str(rp.get("updated_at") or "")
            if self._is_tombstoned(del_prefs, pid, r_upd):
                continue
            lp = local_prefs.get(pid)
            if not lp or r_upd > lp.updated_at:
                self.pref_repo.upsert(ShoppingPreference.from_dict({**rp, "id": pid}))

        # 4. Đồng bộ voucher & favorites (chống trùng theo content_hash, tôn trọng tombstone)
        del_vouchers = deleted_by_type.get("vouchers", {})
        del_favs = deleted_by_type.get("favorites", {})
        local_vouchers = self.voucher_repo.query(limit=250)
        remote_vouchers = {doc_id: data for doc_id, data in self._list_collection(f"{base}/vouchers", token)}
        local_by_hash = {v.content_hash: v for v in local_vouchers if v.content_hash}
        for vhash, v in local_by_hash.items():
            if self._is_tombstoned(del_vouchers, vhash, v.updated_at) or self._is_tombstoned(del_vouchers, v.id, v.updated_at):
                self.voucher_repo.delete(v.id)
                continue
            if vhash not in remote_vouchers:
                self._upsert_doc(f"{base}/vouchers/{vhash}", v.to_dict(), token)
            if v.is_favorite and not self._is_tombstoned(del_favs, vhash, v.updated_at):
                self._upsert_doc(
                    f"{base}/favorites/{vhash}",
                    {"voucherHash": vhash, "productName": v.product_name, "updatedAt": v.updated_at},
                    token,
                )
        pulled_vouchers = 0
        remote_favs = {doc_id: data for doc_id, data in self._list_collection(f"{base}/favorites", token)}
        for vhash, rv in remote_vouchers.items():
            r_upd = str(rv.get("updated_at") or "")
            if self._is_tombstoned(del_vouchers, vhash, r_upd):
                continue
            if vhash not in local_by_hash:
                item = VoucherItem(
                    id=str(rv.get("id") or f"vch-{vhash[:10]}"),
                    product_name=str(rv.get("product_name") or "Voucher đồng bộ"),
                    category=str(rv.get("category") or "Khác"),
                    brand=rv.get("brand"),
                    original_price=rv.get("original_price"),
                    sale_price=rv.get("sale_price"),
                    discount_percent=rv.get("discount_percent"),
                    voucher_code=rv.get("voucher_code"),
                    platform=rv.get("platform"),
                    product_url=rv.get("product_url"),
                    received_at=str(rv.get("received_at") or utc_now_iso()),
                    expiry_date=rv.get("expiry_date"),
                    source_group_id=str(rv.get("source_group_id") or ""),
                    source_group_name=str(rv.get("source_group_name") or ""),
                    match_score=float(rv.get("match_score") or 0.5),
                    analysis_method=str(rv.get("analysis_method") or "SYNC"),
                    confidence=float(rv.get("confidence") or 0.5),
                    reason=str(rv.get("reason") or "Đồng bộ từ thiết bị khác"),
                    raw_message=str(rv.get("raw_message") or ""),
                    is_favorite=(vhash in remote_favs and vhash not in del_favs),
                    content_hash=vhash,
                )
                self.voucher_repo.save(item)
                pulled_vouchers += 1

        # 5. Đồng bộ V7 collections: wishlist, price_history, reminders, budgets
        if self.wishlist_repo is not None:
            del_w = deleted_by_type.get("wishlist", {})
            rem_w = {doc_id: data for doc_id, data in self._list_collection(f"{base}/wishlist", token)}
            loc_w = {w.id: w for w in self.wishlist_repo.list_all()}
            for wid, w in loc_w.items():
                if self._is_tombstoned(del_w, wid, w.updated_at):
                    self.wishlist_repo.delete(wid)
                    continue
                rw = rem_w.get(wid)
                if not rw or w.updated_at >= str(rw.get("updated_at") or ""):
                    self._upsert_doc(f"{base}/wishlist/{wid}", w.to_dict(), token)
            for wid, rw in rem_w.items():
                r_upd = str(rw.get("updated_at") or "")
                if self._is_tombstoned(del_w, wid, r_upd):
                    continue
                lw = loc_w.get(wid)
                if not lw or r_upd > lw.updated_at:
                    self.wishlist_repo.upsert(WishlistItem.from_dict({**rw, "id": wid}))

        if self.price_repo is not None:
            rem_p = {doc_id: data for doc_id, data in self._list_collection(f"{base}/price_history", token)}
            loc_p = {p.id: p for p in self.price_repo.list_all(limit=300)}
            for pid, p in loc_p.items():
                if pid not in rem_p:
                    self._upsert_doc(f"{base}/price_history/{pid}", p.to_dict(), token)
            for pid, rp in rem_p.items():
                if pid not in loc_p:
                    self.price_repo.upsert(PriceHistoryEntry.from_dict({**rp, "id": pid}))

        if self.reminder_repo is not None:
            del_r = deleted_by_type.get("reminders", {})
            rem_r = {doc_id: data for doc_id, data in self._list_collection(f"{base}/reminders", token)}
            loc_r = {r.id: r for r in self.reminder_repo.list_all(include_cancelled=True)}
            for rid, r in loc_r.items():
                if self._is_tombstoned(del_r, rid, r.updated_at):
                    self.reminder_repo.delete(rid)
                    continue
                rr = rem_r.get(rid)
                if not rr or r.updated_at >= str(rr.get("updated_at") or ""):
                    self._upsert_doc(f"{base}/reminders/{rid}", r.to_dict(), token)
            for rid, rr in rem_r.items():
                r_upd = str(rr.get("updated_at") or "")
                if self._is_tombstoned(del_r, rid, r_upd):
                    continue
                lr = loc_r.get(rid)
                if not lr or r_upd > lr.updated_at:
                    self.reminder_repo.upsert(ReminderItem.from_dict({**rr, "id": rid}))

        if self.budget_repo is not None:
            del_b = deleted_by_type.get("budgets", {})
            rem_b = {doc_id: data for doc_id, data in self._list_collection(f"{base}/budgets", token)}
            loc_b = {b.id: b for b in self.budget_repo.list_by_period()}
            for bid, b in loc_b.items():
                if self._is_tombstoned(del_b, bid, b.updated_at):
                    self.budget_repo.delete(bid)
                    continue
                rb = rem_b.get(bid)
                if not rb or b.updated_at >= str(rb.get("updated_at") or ""):
                    self._upsert_doc(f"{base}/budgets/{bid}", b.to_dict(), token)
            for bid, rb in rem_b.items():
                r_upd = str(rb.get("updated_at") or "")
                if self._is_tombstoned(del_b, bid, r_upd):
                    continue
                lb = loc_b.get(bid)
                if not lb or r_upd > lb.updated_at:
                    self.budget_repo.upsert(
                        BudgetEntry(
                            id=bid,
                            category=str(rb.get("category") or "Khác"),
                            monthly_limit=int(rb.get("monthly_limit") or 0),
                            spent_amount=int(rb.get("spent_amount") or 0),
                            period_ym=str(rb.get("period_ym") or self.budget_repo.current_period()),
                            updated_at=r_upd or utc_now_iso(),
                        )
                    )

        # 6. Đồng bộ cài đặt KHÔNG nhạy cảm (tuyệt đối không sync Gemini API Key hay mật khẩu)
        non_sensitive = {
            "theme_mode": settings.get("theme_mode", "system"),
            "daily_ai_limit": settings.get("daily_ai_limit", 30),
            "gemini_model": settings.get("gemini_model", "gemini-2.5-flash-lite"),
            "notify_sound": settings.get("notify_sound", True),
            "notify_dnd_enabled": settings.get("notify_dnd_enabled", False),
            "notify_dnd_start": settings.get("notify_dnd_start", "23:00"),
            "notify_dnd_end": settings.get("notify_dnd_end", "07:00"),
            "ai_learning_enabled": settings.get("ai_learning_enabled", True),
            "price_drop_alert_percent": settings.get("price_drop_alert_percent", 10),
            "security_block_suspicious_links": settings.get("security_block_suspicious_links", True),
            "reminder_default_lead_minutes": settings.get("reminder_default_lead_minutes", 15),
            "updatedAt": utc_now_iso(),
        }
        self._upsert_doc(f"{base}/settings/general", non_sensitive, token)

        # 7. Đồng bộ thống kê AI hôm nay
        today_usage = self.usage_repo.get_today_usage()
        today_str = utc_now_iso()[:10]
        self._upsert_doc(f"{base}/usage/{today_str}", {**today_usage, "date": today_str, "updatedAt": utc_now_iso()}, token)

        last_sync = utc_now_iso()
        self.settings_repo.set_many({"last_sync_at": last_sync, "firebase_last_status": "synced"})
        return {
            "last_sync_at": last_sync,
            "queue_flushed": q_ok,
            "queue_failed": q_fail,
            "pulled_vouchers": pulled_vouchers,
            "groups_synced": len(local_groups) + len(remote_groups),
        }

    def list_devices(self) -> list[dict[str, Any]]:
        project, uid, token = self.ensure_session()
        base = self._user_base_url(project, uid)
        return [data for _, data in self._list_collection(f"{base}/devices", token)]
