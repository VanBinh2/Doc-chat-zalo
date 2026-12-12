"""Dịch vụ kiểm tra liên kết & tin nhắn nghi ngờ lừa đảo (Security Scanner V7.0)."""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from urllib.parse import urlparse

from app.models.entities import SecurityScanReport
from app.repositories.v7_repositories import SecurityScanRepository
from app.utils.text_utils import norm_vi

URL_EXTRACT_RE = re.compile(r"(?:https?://|hxxps?://|www\.)[^\s<>\"'\]\)]+", re.IGNORECASE)

SHORTENER_DOMAINS = frozenset({
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly",
    "cutt.ly", "rb.gy", "rebrand.ly", "shorturl.at", "s.id", "v.gd", "tiny.cc",
    "lnk.to", "clck.ru", "shr.tn", "0rz.tw",
})

TRUSTED_ECOMMERCE_HOSTS = (
    "shopee.vn", "shope.ee", "lazada.vn", "s.lazada.vn", "tiki.vn",
    "tiktok.com", "vt.tiktok.com", "sendo.vn", "thegioididong.com",
    "dienmayxanh.com", "fptshop.com.vn", "cellphones.com.vn", "zalo.me",
)

SUSPICIOUS_TLDS = frozenset({
    "tk", "ml", "ga", "cf", "gq", "top", "xyz", "click", "icu", "work", "cfd", "buzz",
})

PHISHING_KEYWORDS = (
    "nhap ma otp", "gui otp", "xac minh tai khoan", "tai khoan bi khoa",
    "trung thuong lon", "nhan qua mien phi ngay", "chuyen khoan xac nhan",
    "nhap mat khau", "pin ngan hang", "cccd", "the tin dung", "cvv",
    "dang nhap lai gap", "cap nhat thong tin ngan hang",
)

CREDENTIAL_PATTERNS = (
    re.compile(r"\b(?:otp|ma\s*xac\s*thuc|mat\s*khau|password|ma\s*pin|cvv|so\s*the)\b", re.IGNORECASE),
)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _has_homograph_or_mixed_script(host: str) -> bool:
    if "xn--" in host.lower():
        return True
    scripts: set[str] = set()
    for ch in host:
        if not ch.isalpha():
            continue
        if ord(ch) > 127:
            name = unicodedata.name(ch, "")
            if "CYRILLIC" in name:
                scripts.add("CYRILLIC")
            elif "GREEK" in name:
                scripts.add("GREEK")
            else:
                scripts.add("NON_ASCII")
        else:
            scripts.add("LATIN")
    return ("CYRILLIC" in scripts or "GREEK" in scripts or "NON_ASCII" in scripts) and "LATIN" in scripts


class SecurityScannerService:
    """Phân tích dấu hiệu rủi ro liên kết/tin nhắn (heuristic) và chặn tự động mở link nghi ngờ."""

    def __init__(self, scan_repo: SecurityScanRepository | None = None) -> None:
        self.scan_repo = scan_repo

    @staticmethod
    def extract_urls(text: str) -> list[str]:
        raw = URL_EXTRACT_RE.findall(text or "")
        cleaned: list[str] = []
        for u in raw:
            val = u.rstrip(".,;:!?")
            if val.lower().startswith("www."):
                val = "https://" + val
            if val not in cleaned:
                cleaned.append(val)
        return cleaned

    def scan_url(self, url: str) -> tuple[str, list[str]]:
        warnings: list[str] = []
        score = 0
        raw = (url or "").strip()
        if not raw:
            return "LOW", []

        if raw.lower().startswith("hxxp"):
            warnings.append("URL bị làm mờ giao thức (hxxp://) — dấu hiệu thường gặp ở link nghi ngờ.")
            score += 3

        normalized = re.sub(r"^hxxp", "http", raw, flags=re.IGNORECASE)
        try:
            parsed = urlparse(normalized)
        except Exception:
            return "HIGH", ["URL sai định dạng hoặc không phân tích được cấu trúc tên miền."]

        host = (parsed.hostname or "").lower().strip(".")
        if parsed.scheme not in ("http", "https") or not host or "." not in host:
            warnings.append("URL không hợp lệ hoặc thiếu tên miền chuẩn.")
            score += 3

        if parsed.scheme == "http":
            warnings.append("Liên kết không sử dụng HTTPS (kết nối không được mã hóa).")
            score += 2

        if "@" in (parsed.netloc or ""):
            warnings.append("URL chứa ký tự '@' đánh lừa tên miền đích.")
            score += 3

        # Địa chỉ IP trực tiếp
        try:
            ipaddress.ip_address(host.strip("[]"))
            warnings.append("Liên kết trỏ trực tiếp tới địa chỉ IP thay vì tên miền chính thức.")
            score += 3
        except ValueError:
            pass

        # Punycode / Homograph
        if host and _has_homograph_or_mixed_script(host):
            warnings.append("Tên miền chứa ký tự Punycode (xn--) hoặc ký tự lai dễ giả mạo thương hiệu.")
            score += 3

        # Rút gọn liên kết
        if host in SHORTENER_DOMAINS or any(host.endswith("." + d) for d in SHORTENER_DOMAINS):
            warnings.append(f"Sử dụng dịch vụ rút gọn liên kết ({host}), chưa thấy đích đến thực tế.")
            score += 2

        # TLD rủi ro cao
        tld = host.rsplit(".", 1)[-1] if "." in host else ""
        if tld in SUSPICIOUS_TLDS:
            warnings.append(f"Tên miền dùng đuôi '.{tld}' thường bị lạm dụng phát tán lừa đảo.")
            score += 2

        # Kiểm tra domain giả mạo (typosquatting / lookalike)
        for trusted in TRUSTED_ECOMMERCE_HOSTS:
            if host == trusted or host.endswith("." + trusted):
                break
            trusted_base = trusted.split(".")[0]
            host_base = host.split(".")[0]
            if host_base != trusted_base and len(host_base) >= 4:
                dist = _levenshtein(host_base.replace("0", "o").replace("1", "l"), trusted_base)
                if dist <= 1 or (trusted_base in host and trusted not in host):
                    warnings.append(f"Tên miền '{host}' có dấu hiệu giả mạo giống '{trusted}'.")
                    score += 3
                    break

        if score >= 3:
            return "HIGH", warnings
        if score >= 1:
            return "MEDIUM", warnings
        return "LOW", []

    def scan_text(
        self,
        text: str,
        explicit_url: str | None = None,
        voucher_id: str = "",
        persist: bool = True,
    ) -> SecurityScanReport:
        urls = self.extract_urls(text or "")
        if explicit_url and explicit_url.strip() and explicit_url.strip() not in urls:
            urls.insert(0, explicit_url.strip())

        warnings: list[str] = []
        max_rank = 0  # 0 LOW, 1 MEDIUM, 2 HIGH
        rank_map = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}

        for u in urls:
            lvl, u_warns = self.scan_url(u)
            max_rank = max(max_rank, rank_map.get(lvl, 0))
            for w in u_warns:
                warnings.append(f"[{u[:48]}] {w}")

        txt_norm = re.sub(r"[-_/?=&]+", " ", norm_vi(text or ""))
        phishing_hits = [kw for kw in PHISHING_KEYWORDS if kw in txt_norm]
        if phishing_hits:
            max_rank = 2
            warnings.append(f"Phát hiện cụm từ nghi ngờ lừa đảo / dụ nhập thông tin nhạy cảm: {', '.join(phishing_hits[:3])}.")
        else:
            for pat in CREDENTIAL_PATTERNS:
                if pat.search(txt_norm) and urls:
                    max_rank = 2 if max_rank >= 1 else 1
                    warnings.append("Tin nhắn vừa chứa liên kết vừa nhắc tới OTP/mật khẩu/thông tin thẻ.")
                    break

        risk_level = "HIGH" if max_rank == 2 else ("MEDIUM" if max_rank == 1 else "LOW")
        report = SecurityScanReport(
            risk_level=risk_level,
            urls=urls,
            warnings=list(dict.fromkeys(warnings)),
            allow_auto_open=(risk_level == "LOW"),
        )
        if persist and self.scan_repo is not None:
            self.scan_repo.save(voucher_id, text or (explicit_url or ""), report)
        return report
