"""Dịch vụ theo dõi lịch sử giá thực tế (Price Tracker) từ voucher đã thu thập."""

from __future__ import annotations

import re
import uuid
from typing import Any

from app.models.entities import PriceHistoryEntry, VoucherItem, WishlistItem, utc_now_iso
from app.repositories.v7_repositories import PriceHistoryRepository, WishlistRepository
from app.utils.text_utils import norm_vi

KNOWN_BRANDS = (
    "adidas", "nike", "puma", "converse", "vans", "new balance", "anta", "bitis", "biti's",
    "clear", "head & shoulders", "dove", "sunsilk", "tresemme", "pantene", "romano", "x-men",
    "coolmate", "uniqlo", "yody", "canifa", "owen", "routine", "apple", "samsung", "xiaomi",
    "sony", "ankers", "anker", "baseus", "locknlock", "sunhouse", "philips",
)

VARIANT_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?\s*(?:ml|l|g|kg|gb|tb|inch|cm|mm)|size\s*\d{2,3}|sz\s*\d{2,3}|[xsml]{1,3}xl|[sml])\b",
    re.IGNORECASE,
)


def extract_variant_size(text: str) -> str:
    matches = [re.sub(r"\s+", "", m.group(1)).lower() for m in VARIANT_RE.finditer(text or "")]
    seen: list[str] = []
    for item in matches:
        if item not in seen:
            seen.append(item)
    return " ".join(seen[:3])


def detect_brand(product_name: str, explicit_brand: str | None = None) -> str:
    if explicit_brand and explicit_brand.strip():
        return explicit_brand.strip()
    low = norm_vi(product_name)
    for b in KNOWN_BRANDS:
        if b in low:
            return b.title()
    return ""


def canonicalize_product(product_name: str, brand: str | None = None) -> tuple[str, str, str]:
    """Chuẩn hóa tên sản phẩm, tách thương hiệu và dung tích/kích thước biến thể."""
    detected_brand = detect_brand(product_name, brand)
    variant = extract_variant_size(product_name)
    cleaned = norm_vi(product_name)
    # Loại bỏ từ nhiễu khuyến mãi để gom đúng lịch sử giá cùng sản phẩm
    cleaned = re.sub(r"\b(giam|sale|flash|deal|voucher|ma|chi con|gia|con|free|freeship)\b", " ", cleaned)
    cleaned = re.sub(r"\b\d+\s*(k|tr|trieu|nghin|d|vnd|%)\b", " ", cleaned)
    tokens = [t for t in re.split(r"[^a-z0-9]+", cleaned) if len(t) >= 2]
    base_tokens = tokens[:6]
    if detected_brand:
        bt = norm_vi(detected_brand).replace(" ", "")
        if bt and all(bt not in t for t in base_tokens):
            base_tokens.insert(0, bt)
    key = "-".join(base_tokens) or "san-pham"
    if variant:
        key = f"{key}__{variant.replace(' ', '_')}"
    return key[:90], detected_brand, variant


def voucher_matches_wishlist(voucher: VoucherItem, wish: WishlistItem) -> tuple[bool, list[str]]:
    if not wish.enabled:
        return False, []
    reasons: list[str] = []
    hay = norm_vi(f"{voucher.product_name} {voucher.brand or ''} {voucher.category} {voucher.raw_message}")
    name_norm = norm_vi(wish.name)
    brand_norm = norm_vi(wish.brand)
    cat_norm = norm_vi(wish.category)

    matched_kw = False
    if name_norm and any(tok in hay for tok in name_norm.split() if len(tok) >= 2):
        matched_kw = True
        reasons.append(f"Khớp tên '{wish.name}'")
    if wish.keywords:
        hits = [kw for kw in wish.keywords if norm_vi(kw) in hay]
        if hits:
            matched_kw = True
            reasons.append(f"Khớp từ khóa Wishlist: {', '.join(hits[:3])}")
    if brand_norm and brand_norm in hay:
        matched_kw = True
        reasons.append(f"Đúng thương hiệu {wish.brand}")
    if not matched_kw and cat_norm and cat_norm != "khac" and cat_norm == norm_vi(voucher.category):
        matched_kw = True
        reasons.append(f"Cùng danh mục {wish.category}")

    if not matched_kw:
        return False, []

    if wish.max_budget and voucher.sale_price and voucher.sale_price > wish.max_budget:
        return False, []
    if wish.target_price and voucher.sale_price and voucher.sale_price <= wish.target_price:
        reasons.append(f"Đạt giá mục tiêu <= {wish.target_price:,}đ")
    return True, reasons


class PriceTrackerService:
    """Ghi nhận giá thực tế từ voucher thu thập được và phân tích lịch sử giá/so sánh sàn."""

    def __init__(self, price_repo: PriceHistoryRepository, wishlist_repo: WishlistRepository) -> None:
        self.price_repo = price_repo
        self.wishlist_repo = wishlist_repo

    def record_from_voucher(
        self,
        voucher: VoucherItem,
        price_drop_alert_percent: int = 10,
    ) -> dict[str, Any]:
        canonical_key, brand, variant = canonicalize_product(voucher.product_name, voucher.brand)
        entry: PriceHistoryEntry | None = None
        alerts: list[str] = []

        if voucher.sale_price and voucher.sale_price > 0:
            prev_rows = self.price_repo.list_by_canonical_key(canonical_key)
            prev_prices = [r.sale_price for r in prev_rows if r.sale_price and r.sale_price > 0]
            entry = PriceHistoryEntry(
                id=f"ph-{uuid.uuid4().hex[:10]}",
                canonical_key=canonical_key,
                product_name=voucher.product_name,
                brand=brand,
                variant_size=variant,
                platform=voucher.platform or "",
                original_price=voucher.original_price,
                sale_price=voucher.sale_price,
                discount_percent=voucher.discount_percent,
                voucher_id=voucher.id,
                voucher_code=voucher.voucher_code or "",
                recorded_at=voucher.received_at or utc_now_iso(),
            )
            self.price_repo.upsert(entry)

            if prev_prices:
                prev_min = min(prev_prices)
                prev_avg = sum(prev_prices) / len(prev_prices)
                if voucher.sale_price < prev_min:
                    alerts.append(f"Giá thấp kỷ lục mới: {voucher.sale_price:,}đ (trước đó thấp nhất {prev_min:,}đ)")
                elif prev_avg > 0:
                    drop_pct = ((prev_avg - voucher.sale_price) / prev_avg) * 100.0
                    if drop_pct >= max(1, price_drop_alert_percent):
                        alerts.append(f"Giảm {drop_pct:.0f}% so với giá trung bình {int(prev_avg):,}đ")

        # Kiểm tra khớp Wishlist & giá mục tiêu
        for w in self.wishlist_repo.list_enabled():
            ok, reasons = voucher_matches_wishlist(voucher, w)
            if ok:
                if w.target_price and voucher.sale_price and voucher.sale_price <= w.target_price:
                    alerts.append(f"Wishlist '{w.name}' đạt giá mục tiêu ({voucher.sale_price:,}đ <= {w.target_price:,}đ)")
                else:
                    alerts.append(f"Khớp Wishlist '{w.name}': {'; '.join(reasons)}")

        return {
            "canonical_key": canonical_key,
            "entry": entry,
            "alerts": alerts,
        }

    def analyze_product(self, canonical_key: str) -> dict[str, Any]:
        entries = self.price_repo.list_by_canonical_key(canonical_key)
        priced = [e for e in entries if e.sale_price and e.sale_price > 0]
        if not priced:
            return {
                "canonical_key": canonical_key,
                "samples": 0,
                "min_price": None,
                "max_price": None,
                "avg_price": None,
                "latest_price": None,
                "platform_comparison": [],
                "entries": entries,
            }

        vals = [int(e.sale_price) for e in priced if e.sale_price is not None]
        by_platform: dict[str, list[int]] = {}
        for e in priced:
            plat = e.platform or "Không rõ sàn"
            by_platform.setdefault(plat, []).append(int(e.sale_price or 0))

        comp = [
            {
                "platform": plat,
                "min_price": min(pvals),
                "avg_price": int(round(sum(pvals) / len(pvals))),
                "samples": len(pvals),
            }
            for plat, pvals in sorted(by_platform.items(), key=lambda kv: min(kv[1]))
        ]
        return {
            "canonical_key": canonical_key,
            "product_name": priced[-1].product_name,
            "brand": priced[-1].brand,
            "variant_size": priced[-1].variant_size,
            "samples": len(priced),
            "min_price": min(vals),
            "max_price": max(vals),
            "avg_price": int(round(sum(vals) / len(vals))),
            "latest_price": vals[-1],
            "platform_comparison": comp,
            "entries": entries,
        }
