"""Dịch vụ bảo mật thông tin nhạy cảm: Windows DPAPI, Credential Manager và ẩn thông tin bí mật khỏi log."""

from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import os
from ctypes import wintypes
from pathlib import Path
from typing import Any


SECRET_KEYS = ("gemini_api_key", "firebase_password", "firebase_refresh_token", "firebase_id_token")


class SecurityStorageError(RuntimeError):
    """Lỗi rõ ràng khi kho lưu trữ bảo mật Windows (Credential Manager/DPAPI) thất bại."""


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi_encrypt(raw: bytes) -> bytes:
    """Mã hóa dữ liệu bằng Windows DPAPI (gắn chặt với tài khoản Windows hiện tại)."""
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw)
    blob_in = _DATA_BLOB(len(raw), buf)
    blob_out = _DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), "SmartVoucherAI_V6", None, None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_decrypt(enc: bytes) -> bytes:
    """Giải mã dữ liệu đã mã hóa bằng Windows DPAPI."""
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    buf = (ctypes.c_byte * len(enc)).from_buffer_copy(enc)
    blob_in = _DATA_BLOB(len(enc), buf)
    blob_out = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


class SecurityService:
    """Quản lý lưu trữ an toàn API Key và token phiên đăng nhập (tuyệt đối không fallback plaintext)."""

    SERVICE_NAME = "SmartVoucherAI_V6"

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.vault_path = data_dir / "vault.dat"
        self.key_path = data_dir / ".vault_salt"
        self._backend = self._detect_backend()

    def _detect_backend(self) -> str:
        if os.name == "nt":
            try:
                import keyring  # noqa: F401
                return "Windows Credential Manager + DPAPI"
            except Exception:
                return "Windows DPAPI"
        return "Local Sealed Vault (Non-Windows)"

    @property
    def backend_name(self) -> str:
        return self._backend

    def _machine_key(self) -> bytes:
        if not self.key_path.exists():
            self.key_path.write_bytes(os.urandom(32))
            try:
                os.chmod(self.key_path, 0o600)
            except OSError:
                pass
        salt = self.key_path.read_bytes()
        return hashlib.sha256(salt + str(self.data_dir.resolve()).encode("utf-8")).digest()

    def _xor_stream(self, data: bytes, key: bytes, nonce: bytes) -> bytes:
        out = bytearray()
        counter = 0
        while len(out) < len(data):
            block = hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
            out.extend(block)
            counter += 1
        return bytes(a ^ b for a, b in zip(data, out[: len(data)]))

    def _seal(self, payload: dict[str, str]) -> bytes:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if os.name == "nt":
            try:
                return b"DPAPI1:" + base64.b64encode(_dpapi_encrypt(raw))
            except Exception as exc:
                raise SecurityStorageError(
                    f"Windows DPAPI không thể mã hóa dữ liệu bảo mật: {exc}"
                ) from exc
        nonce = os.urandom(16)
        key = self._machine_key()
        cipher = self._xor_stream(raw, key, nonce)
        mac = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
        return b"SEAL1:" + base64.b64encode(nonce + mac + cipher)

    def _unseal(self, blob: bytes) -> dict[str, str]:
        if blob.startswith(b"DPAPI1:"):
            raw = _dpapi_decrypt(base64.b64decode(blob[7:]))
            return json.loads(raw.decode("utf-8"))
        if blob.startswith(b"SEAL1:"):
            decoded = base64.b64decode(blob[6:])
            nonce, mac, cipher = decoded[:16], decoded[16:48], decoded[48:]
            key = self._machine_key()
            expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
            if not hmac.compare_digest(mac, expected):
                raise ValueError("Dữ liệu vault bị hỏng hoặc không hợp lệ")
            raw = self._xor_stream(cipher, key, nonce)
            return json.loads(raw.decode("utf-8"))
        raise ValueError("Định dạng vault không được hỗ trợ")

    def _load_vault(self) -> dict[str, str]:
        if not self.vault_path.exists():
            return {}
        try:
            return self._unseal(self.vault_path.read_bytes())
        except Exception:
            return {}

    def _save_vault(self, data: dict[str, str]) -> None:
        sealed = self._seal(data)
        tmp = self.vault_path.with_suffix(".tmp")
        tmp.write_bytes(sealed)
        tmp.replace(self.vault_path)
        try:
            os.chmod(self.vault_path, 0o600)
        except OSError:
            pass

    def set_secret(self, name: str, value: str) -> None:
        """Lưu khóa bí mật an toàn qua Credential Manager + DPAPI (báo lỗi rõ nếu không lưu bảo mật được)."""
        keyring_ok = False
        keyring_err: Exception | None = None
        if os.name == "nt":
            try:
                import keyring
                if value:
                    keyring.set_password(self.SERVICE_NAME, name, value)
                else:
                    try:
                        keyring.delete_password(self.SERVICE_NAME, name)
                    except Exception:
                        pass
                keyring_ok = True
            except Exception as exc:
                keyring_err = exc

        vault = self._load_vault()
        if value:
            vault[name] = value
        else:
            vault.pop(name, None)

        try:
            self._save_vault(vault)
        except Exception as dpapi_exc:
            if not keyring_ok:
                raise SecurityStorageError(
                    f"Không thể lưu bí mật an toàn (Keyring: {keyring_err}; Vault: {dpapi_exc}). "
                    "Ứng dụng từ chối lưu khóa dạng văn bản thuần."
                ) from dpapi_exc

    def delete_secret(self, name: str) -> None:
        self.set_secret(name, "")

    def get_secret(self, name: str, default: str = "") -> str:
        """Đọc khóa bí mật từ Credential Manager hoặc DPAPI vault."""
        vault = self._load_vault()
        if name in vault:
            return vault[name]
        if os.name == "nt":
            try:
                import keyring
                val = keyring.get_password(self.SERVICE_NAME, name)
                if val:
                    return val
            except Exception:
                pass
        return default

    def clear_all_secrets(self) -> None:
        """Xóa toàn bộ API Key và thông tin đăng nhập khỏi thiết bị."""
        if os.name == "nt":
            try:
                import keyring
                for k in SECRET_KEYS:
                    try:
                        keyring.delete_password(self.SERVICE_NAME, k)
                    except Exception:
                        pass
            except Exception:
                pass
        if self.vault_path.exists():
            self.vault_path.unlink()

    @staticmethod
    def mask_secret(secret: str) -> str:
        """Che giá trị bí mật khi hiển thị trạng thái hoặc thông báo lỗi."""
        if not secret:
            return "(chưa cấu hình)"
        if len(secret) <= 8:
            return "****"
        return f"{secret[:4]}...{secret[-4:]}"

    @staticmethod
    def sanitize_log_text(text: str, secrets: list[str] | None = None) -> str:
        """Đảm bảo API Key, refresh token hoặc mật khẩu không bao giờ xuất hiện trong file log."""
        cleaned = text
        for sec in secrets or []:
            if sec and len(sec) >= 4:
                cleaned = cleaned.replace(sec, "[REDACTED]")
        # Ẩn các mẫu Google API Key nếu vô tình xuất hiện trong URL hoặc stacktrace
        import re
        cleaned = re.sub(r"AIza[0-9A-Za-z\-_]{20,}", "[REDACTED_KEY]", cleaned)
        cleaned = re.sub(r"(?i)(key|password|refresh_token|id_token)=([^&\s\"']+)", r"\1=[REDACTED]", cleaned)
        return cleaned

    def has_gemini_key(self) -> bool:
        return bool(self.get_secret("gemini_api_key"))

    def has_firebase_session(self) -> bool:
        return bool(self.get_secret("firebase_refresh_token") or self.get_secret("firebase_id_token"))
