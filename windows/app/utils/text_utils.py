"""Công cụ xử lý văn bản tiếng Việt, ẩn PII, trích xuất giá/mã/%/URL và phân tích nhu cầu tự nhiên."""

from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from typing import Any

from app.models.entities import ShoppingPreference

# Ánh xạ nền tảng thương mại điện tử phổ biến tại Việt Nam
PLATFORM_KEYWORDS = {
    "Shopee": ["shopee", "shope.ee", "shp.ee", "s.shopee.vn"],
    "Lazada": ["lazada", "s.lazada.vn", "lzd.co"],
    "Tiki": ["tiki", "tiki.vn"],
    "TikTok Shop": ["tiktok", "tiktokshop", "vt.tiktok.com"],
    "Sendo": ["sendo", "sendo.vn"],
}

# Ánh xạ thương hiệu phổ biến phục vụ trích xuất offline
KNOWN_BRANDS = [
    "Adidas",
    "Nike",
    "Puma",
    "Converse",
    "Vans",
    "New Balance",
    "Biti's",
    "Ananas",
    "Clear",
    "Dove",
    "Pantene",
    "Sunsilk",
    "Head & Shoulders",
    "Tresemme",
    "L'Oreal",
    "Cocoon",
    "Nguyen Xuan",
    "Uniqlo",
    "Coolmate",
    "Routine",
    "Yody",
    "Canifa",
    "Zara",
    "H&M",
    "Levi's",
]

# Các từ tiếng Anh/Việt viết hoa dễ nhầm với mã voucher
NON_VOUCHER_UPPER = {
    "ZALO",
    "SHOPEE",
    "LAZADA",
    "TIKI",
    "TIKTOK",
    "SENDO",
    "SALE",
    "FLASH",
    "HOT",
    "DEAL",
    "FREE",
    "SHIP",
    "FREESHIP",
    "VOUCHER",
    "HTTP",
    "HTTPS",
    "LINK",
    "MUA",
    "NGAY",
    "GIAM",
    "GIA",
    "FULL",
    "SIZE",
    "CHINH",
    "HANG",
    "NEW",
    "VN",
    "VND",
    "HTML",
    "COM",
    "HIGH",
    "MEDIUM",
    "LOW",
}


def norm_vi(text: str) -> str:
    """Chuẩn hóa văn bản tiếng Việt về chữ thường không dấu, gom khoảng trắng."""
    if not text:
        return ""
    lowered = text.lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip()


def normalize_message(text: str) -> str:
    """Chuẩn hóa Unicode NFC và dọn khoảng trắng thừa để phân tích và chống trùng lặp."""
    if not text:
        return ""
    nfc = unicodedata.normalize("NFC", text)
    return re.sub(r"[ \t]+", " ", nfc).strip()


def content_hash(text: str) -> str:
    """Tạo mã băm SHA-256 ổn định từ nội dung đã chuẩn hóa không dấu."""
    normalized = norm_vi(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def redact_pii(text: str) -> str:
    """Loại bỏ số điện thoại, email hoặc thông tin cá nhân không cần thiết trước khi gửi Gemini AI."""
    if not text:
        return ""
    # Che số điện thoại Việt Nam (03, 05, 07, 08, 09 hoặc +84)
    cleaned = re.sub(r"(?<!\d)(?:\+?84|0)(?:3|5|7|8|9)\d{8}(?!\d)", "[SĐT]", text)
    # Che địa chỉ email
    cleaned = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]", cleaned)
    return cleaned


def extract_urls(text: str) -> list[str]:
    """Trích xuất các liên kết HTTP/HTTPS có trong nội dung thông báo."""
    if not text:
        return []
    urls = re.findall(r"https?://[^\s<>\]\"')]+", text)
    return [u.rstrip(".,;:!?") for u in urls]


def detect_platform(text: str, urls: list[str] | None = None) -> str | None:
    """Xác định sàn thương mại điện tử dựa trên URL hoặc từ khóa."""
    combined = norm_vi(text + " " + " ".join(urls or []))
    for platform_name, patterns in PLATFORM_KEYWORDS.items():
        if any(p in combined for p in patterns):
            return platform_name
    return None


def detect_brand(text: str) -> str | None:
    """Nhận diện thương hiệu xuất hiện trong tin nhắn."""
    normed = norm_vi(text)
    for brand in KNOWN_BRANDS:
        b_norm = norm_vi(brand)
        if re.search(r"(?<!\w)" + re.escape(b_norm) + r"(?!\w)", normed):
            return brand
    return None


def _parse_single_price_value(raw_num: str, unit: str) -> int | None:
    """Chuyển đổi chuỗi số và đơn vị tiền Việt Nam (k, nghìn, tr, triệu, đ) thành VND."""
    unit_norm = norm_vi(unit)
    cleaned = raw_num.strip()

    # Trường hợp phân tách hàng nghìn kiểu VN: 1.200.000 hoặc 699.000
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", cleaned):
        digits = re.sub(r"[.,]", "", cleaned)
        val = int(digits)
    else:
        # Số thập phân kiểu 1.5tr hoặc 1,2 triệu hoặc 699k
        normalized_num = cleaned.replace(",", ".")
        try:
            float_val = float(normalized_num)
        except ValueError:
            return None
        if unit_norm in ("tr", "trieu", "cu"):
            val = int(round(float_val * 1_000_000))
        elif unit_norm in ("k", "nghin", "ngan"):
            val = int(round(float_val * 1_000))
        else:
            val = int(round(float_val))

    if unit_norm in ("tr", "trieu", "cu") and val < 10_000:
        val *= 1_000_000
    elif unit_norm in ("k", "nghin", "ngan") and val < 10_000:
        val *= 1_000

    # Bỏ qua các số quá nhỏ hoặc bất hợp lý (ví dụ 5đ, năm 2026)
    if val < 1_000 or val > 500_000_000:
        return None
    return val


def extract_prices(text: str) -> list[int]:
    """Trích xuất danh sách mức giá hợp lệ (đơn vị VND) trong văn bản."""
    if not text:
        return []
    pattern = re.compile(
        r"(?<![A-Za-z0-9])(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d{1,2})?)\s*"
        r"(triệu|trieu|tr|củ|cu|nghìn|nghin|ngàn|ngan|k|vnđ|vnd|đ|d)\b",
        re.IGNORECASE,
    )
    prices: list[int] = []
    for num_str, unit in pattern.findall(text):
        parsed = _parse_single_price_value(num_str, unit)
        if parsed is not None:
            prices.append(parsed)
    return prices


def extract_price_vnd(text: str) -> int | None:
    """Trích xuất một mốc giá VND đại diện (ưu tiên giá trần cao nhất trong câu hỏi)."""
    prices = extract_prices(text)
    return max(prices) if prices else None


def extract_discount_percent(text: str) -> int | None:
    """Trích xuất phần trăm giảm giá (ví dụ: giảm 42%, -30%, sale 50%)."""
    if not text:
        return None
    patterns = [
        r"(?:giảm|giam|sale|off|ưu\s*đãi|uu\s*dai|từ|tu)\s*[:\-]?\s*(\d{1,2})\s*%",
        r"-\s*(\d{1,2})\s*%",
        r"(\d{1,2})\s*%",
    ]
    for pat in patterns:
        matches = re.findall(pat, text, flags=re.IGNORECASE)
        for m in matches:
            pct = int(m)
            if 5 <= pct <= 95:
                return pct
    return None


def extract_voucher_codes(text: str) -> list[str]:
    """Trích xuất mã voucher có thể xuất hiện sau từ khóa hoặc dạng chữ hoa+số."""
    if not text:
        return []
    found: list[str] = []
    # Ưu tiên các mã đi sau từ khóa rõ ràng: Mã, Code, Voucher, Nhập mã
    explicit = re.findall(
        r"(?:mã|ma|code|voucher|nhập|nhap)\s*[:\-]?\s*([A-Z0-9][A-Z0-9_-]{3,20})\b",
        text,
        flags=re.IGNORECASE,
    )
    for item in explicit:
        code = item.upper()
        if code not in NON_VOUCHER_UPPER and any(c.isalpha() for c in code):
            if code not in found:
                found.append(code)

    # Tìm token chữ in hoa có chứa ít nhất 1 chữ cái và 1 chữ số (ví dụ SHOE50, CLEAR20K)
    token_matches = re.findall(r"\b([A-Z]{2,}[0-9]{1,}[A-Z0-9]*|[A-Z0-9]*[0-9]+[A-Z]{2,})\b", text)
    for token in token_matches:
        if token not in NON_VOUCHER_UPPER and 4 <= len(token) <= 20:
            if token not in found:
                found.append(token)
    return found


def parse_natural_preference(text: str) -> list[ShoppingPreference]:
    """Phân tách câu nhu cầu mua sắm tự nhiên tiếng Việt thành danh sách ShoppingPreference."""
    if not text or not text.strip():
        return []
    # Tách theo dấu phẩy, chấm phẩy, xuống dòng hoặc từ nối " và "
    clauses = re.split(r"[,;\n]+|\s+và\s+", text.strip(), flags=re.IGNORECASE)
    results: list[ShoppingPreference] = []

    category_hints = [
        ("Giày dép", ["giay", "sneaker", "sandal", "dep", "boot"]),
        ("Chăm sóc tóc", ["dau goi", "dau xa", "cham soc toc", "duong toc", "toc"]),
        ("Quần áo", ["quan ao", "ao thun", "ao phong", "ao khoac", "hoodie", "quan jean", "quan", "ao"]),
        ("Mỹ phẩm", ["sua rua mat", "kem chong nang", "my pham", "son", "serum"]),
    ]

    for raw_clause in clauses:
        clause = raw_clause.strip()
        if len(clause) < 3:
            continue
        normed = norm_vi(clause)
        # Loại bỏ cụm mở đầu như "tôi muốn mua", "cần tìm"
        cleaned_name = re.sub(
            r"^(toi\s+muon\s+mua|muon\s+mua|can\s+mua|can\s+tim|tim\s+mua)\s+",
            "",
            normed,
        ).strip()

        prices = extract_prices(clause)
        max_price = None
        min_price = None
        if prices:
            if any(w in normed for w in ["duoi", "toi da", "<=", "khong qua", "tam"]):
                max_price = max(prices)
            elif any(w in normed for w in ["tren", "tu", ">="]):
                min_price = min(prices)
            else:
                max_price = max(prices)

        min_discount = extract_discount_percent(clause)
        brand = detect_brand(clause) or ""
        platform_name = detect_platform(clause) or ""

        detected_cat = "Khác"
        for cat_name, hints in category_hints:
            if any(h in normed for h in hints):
                detected_cat = cat_name
                break

        # Rút trích từ khóa cốt lõi từ mệnh đề
        stop_words = {
            "toi", "muon", "mua", "can", "tim", "duoi", "tren", "tu", "tro", "len",
            "giam", "gia", "sale", "dong", "vnd", "trieu", "nghin", "ngan", "tr", "k",
            "nam", "nu", "cho", "va", "hoac", "voi", "cac", "loai",
        }
        words = [
            w for w in re.findall(r"[a-z0-9]+", cleaned_name)
            if w not in stop_words and not w.isdigit() and len(w) >= 2
        ]
        product_label = re.sub(
            r"\b(dưới|duoi|trên|tren|từ|tu|giảm|giam|tối đa|toi da)\b.*$",
            "",
            clause,
            flags=re.IGNORECASE,
        ).strip()
        product_label = re.sub(r"^(Tôi muốn mua|Muốn mua|Cần mua|Tìm)\s+", "", product_label, flags=re.IGNORECASE).strip()
        if not product_label:
            product_label = clause

        pref = ShoppingPreference(
            id=f"pref-{uuid.uuid4().hex[:10]}",
            name=product_label[:80],
            natural_text=clause,
            product_name=product_label[:80],
            category=detected_cat,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            min_discount_percent=min_discount,
            platform=platform_name,
            required_keywords=words[:8],
            exclude_keywords=[],
            priority_level="HIGH" if (max_price or min_discount) else "MEDIUM",
            group_ids=[],
            enabled=True,
        )
        results.append(pref)
    return results


def parse_group_title_and_sender(title: str, sub_text: str = "") -> tuple[str, str]:
    """Tách tên nhóm và tên người gửi một cách linh hoạt từ tiêu đề thông báo Zalo."""
    raw_title = normalize_message(title)
    raw_sub = normalize_message(sub_text)
    if raw_sub:
        return raw_sub, raw_title
    # Một số phiên bản Zalo Desktop hiển thị "Tên Nhóm: Người gửi" hoặc "Người gửi @ Tên Nhóm"
    if " @ " in raw_title:
        sender, grp = raw_title.split(" @ ", 1)
        return grp.strip(), sender.strip()
    if ": " in raw_title:
        grp, sender = raw_title.split(": ", 1)
        return grp.strip(), sender.strip()
    return raw_title, ""
