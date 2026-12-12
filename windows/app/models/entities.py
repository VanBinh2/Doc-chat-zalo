"""Định nghĩa các mô hình dữ liệu (Entities) cho Smart Voucher AI V6."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    """Trả về thời gian UTC chuẩn ISO-8601."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ZaloGroup:
    """Thông tin cấu hình theo dõi một nhóm Zalo."""

    id: str
    zalo_name: str
    display_name: str
    enabled: bool = True
    use_global_preferences: bool = True
    custom_needs: str = ""
    priority_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    min_price: int | None = None
    max_price: int | None = None
    min_discount_percent: int | None = None
    priority_level: str = "MEDIUM"  # HIGH | MEDIUM | LOW
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ZaloGroup":
        return cls(
            id=str(data.get("id", "")),
            zalo_name=str(data.get("zalo_name", "")),
            display_name=str(data.get("display_name") or data.get("zalo_name", "")),
            enabled=bool(data.get("enabled", True)),
            use_global_preferences=bool(data.get("use_global_preferences", True)),
            custom_needs=str(data.get("custom_needs", "")),
            priority_keywords=list(data.get("priority_keywords") or []),
            exclude_keywords=list(data.get("exclude_keywords") or []),
            categories=list(data.get("categories") or []),
            min_price=data.get("min_price"),
            max_price=data.get("max_price"),
            min_discount_percent=data.get("min_discount_percent"),
            priority_level=str(data.get("priority_level") or "MEDIUM"),
            created_at=str(data.get("created_at") or utc_now_iso()),
            updated_at=str(data.get("updated_at") or utc_now_iso()),
        )


@dataclass
class ShoppingPreference:
    """Nhu cầu mua sắm của người dùng (hỗ trợ nhập ngôn ngữ tự nhiên hoặc chi tiết)."""

    id: str
    name: str
    natural_text: str = ""
    product_name: str = ""
    category: str = ""
    brand: str = ""
    min_price: int | None = None
    max_price: int | None = None
    min_discount_percent: int | None = None
    platform: str = ""
    required_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    priority_level: str = "MEDIUM"  # HIGH | MEDIUM | LOW
    group_ids: list[str] = field(default_factory=list)  # Rỗng = áp dụng chung
    enabled: bool = True
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ShoppingPreference":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            natural_text=str(data.get("natural_text", "")),
            product_name=str(data.get("product_name", "")),
            category=str(data.get("category", "")),
            brand=str(data.get("brand", "")),
            min_price=data.get("min_price"),
            max_price=data.get("max_price"),
            min_discount_percent=data.get("min_discount_percent"),
            platform=str(data.get("platform", "")),
            required_keywords=list(data.get("required_keywords") or []),
            exclude_keywords=list(data.get("exclude_keywords") or []),
            priority_level=str(data.get("priority_level") or "MEDIUM"),
            group_ids=list(data.get("group_ids") or []),
            enabled=bool(data.get("enabled", True)),
            created_at=str(data.get("created_at") or utc_now_iso()),
            updated_at=str(data.get("updated_at") or utc_now_iso()),
        )


@dataclass
class AIAnalysisResult:
    """Kết quả chuẩn hóa từ Gemini AI hoặc Bộ lọc Offline."""

    is_relevant: bool
    is_voucher: bool
    confidence: float
    product_name: str | None = None
    category: str | None = None
    brand: str | None = None
    original_price: int | None = None
    sale_price: int | None = None
    discount_percent: int | None = None
    voucher_code: str | None = None
    platform: str | None = None
    expiry_date: str | None = None
    product_url: str | None = None
    priority: str = "MEDIUM"
    reason: str = ""
    analysis_method: str = "OFFLINE"  # AI | OFFLINE | OFFLINE_FALLBACK | CACHE
    matched_keywords: list[str] = field(default_factory=list)
    score: float = 0.0

    def to_schema_dict(self) -> dict[str, Any]:
        """Xuất đúng cấu trúc JSON chuẩn theo đặc tả V6."""
        return {
            "isRelevant": self.is_relevant,
            "isVoucher": self.is_voucher,
            "confidence": round(float(self.confidence), 4),
            "productName": self.product_name,
            "category": self.category,
            "brand": self.brand,
            "originalPrice": self.original_price,
            "salePrice": self.sale_price,
            "discountPercent": self.discount_percent,
            "voucherCode": self.voucher_code,
            "platform": self.platform,
            "expiryDate": self.expiry_date,
            "productUrl": self.product_url,
            "priority": self.priority,
            "reason": self.reason,
        }


@dataclass
class VoucherItem:
    """Bản ghi voucher phù hợp đã lưu vào cơ sở dữ liệu."""

    id: str
    product_name: str
    category: str
    brand: str | None
    original_price: int | None
    sale_price: int | None
    discount_percent: int | None
    voucher_code: str | None
    platform: str | None
    product_url: str | None
    received_at: str
    expiry_date: str | None
    source_group_id: str
    source_group_name: str
    match_score: float
    analysis_method: str
    confidence: float
    reason: str
    raw_message: str
    is_favorite: bool = False
    content_hash: str = ""
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NotificationRecord:
    """Thông báo tiếp nhận từ hệ điều hành hoặc OCR để truy vết và chống trùng lặp."""

    id: str
    source_app: str
    notification_key: str
    group_name_raw: str
    sender_name: str
    title: str
    content: str
    expanded_content: str
    content_hash: str
    status: str  # PROCESSED | IGNORED_UNTRACKED | IGNORED_DUPLICATE | IGNORED_NO_MATCH | ERROR
    matched_group_id: str | None
    voucher_id: str | None
    received_at: str


@dataclass
class DashboardStats:
    """Số liệu thống kê thực tế hiển thị trên Dashboard."""

    tracked_groups_count: int = 0
    total_groups_count: int = 0
    notifications_processed: int = 0
    notifications_ignored: int = 0
    vouchers_today: int = 0
    vouchers_total: int = 0
    favorites_count: int = 0
    ai_calls_today: int = 0
    ai_daily_limit: int = 30
    daily_voucher_series: list[tuple[str, int]] = field(default_factory=list)
    category_distribution: list[tuple[str, int]] = field(default_factory=list)


@dataclass
class PriceHistoryEntry:
    """Bản ghi lịch sử giá thực tế trích từ voucher thu thập được."""

    id: str
    canonical_key: str
    product_name: str
    brand: str = ""
    variant_size: str = ""
    platform: str = ""
    original_price: int | None = None
    sale_price: int | None = None
    discount_percent: int | None = None
    voucher_id: str = ""
    voucher_code: str = ""
    recorded_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PriceHistoryEntry":
        return cls(
            id=str(data.get("id", "")),
            canonical_key=str(data.get("canonical_key", "")),
            product_name=str(data.get("product_name", "")),
            brand=str(data.get("brand") or ""),
            variant_size=str(data.get("variant_size") or ""),
            platform=str(data.get("platform") or ""),
            original_price=data.get("original_price"),
            sale_price=data.get("sale_price"),
            discount_percent=data.get("discount_percent"),
            voucher_id=str(data.get("voucher_id") or ""),
            voucher_code=str(data.get("voucher_code") or ""),
            recorded_at=str(data.get("recorded_at") or utc_now_iso()),
            updated_at=str(data.get("updated_at") or utc_now_iso()),
        )


@dataclass
class WishlistItem:
    """Sản phẩm người dùng muốn mua kèm giá mục tiêu và ngân sách tối đa."""

    id: str
    name: str
    brand: str = ""
    category: str = "Khác"
    keywords: list[str] = field(default_factory=list)
    target_price: int | None = None
    max_budget: int | None = None
    priority_level: str = "MEDIUM"  # HIGH | MEDIUM | LOW
    enabled: bool = True
    notes: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WishlistItem":
        kws = data.get("keywords") or []
        if isinstance(kws, str):
            kws = [x.strip() for x in kws.split(",") if x.strip()]
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            brand=str(data.get("brand") or ""),
            category=str(data.get("category") or "Khác"),
            keywords=list(kws),
            target_price=data.get("target_price"),
            max_budget=data.get("max_budget"),
            priority_level=str(data.get("priority_level") or "MEDIUM"),
            enabled=bool(data.get("enabled", True)),
            notes=str(data.get("notes") or ""),
            created_at=str(data.get("created_at") or utc_now_iso()),
            updated_at=str(data.get("updated_at") or utc_now_iso()),
        )


@dataclass
class ReminderItem:
    """Lịch nhắc voucher sắp hết hạn, bắt đầu sale hoặc hẹn giờ tùy chỉnh."""

    id: str
    voucher_id: str
    title: str
    reminder_type: str = "EXPIRY"  # EXPIRY | SALE_START | CUSTOM
    lead_minutes: int = 15
    trigger_at: str = field(default_factory=utc_now_iso)
    triggered: bool = False
    cancelled: bool = False
    notification_key: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReminderItem":
        return cls(
            id=str(data.get("id", "")),
            voucher_id=str(data.get("voucher_id") or ""),
            title=str(data.get("title") or ""),
            reminder_type=str(data.get("reminder_type") or "EXPIRY"),
            lead_minutes=int(data.get("lead_minutes") or 15),
            trigger_at=str(data.get("trigger_at") or utc_now_iso()),
            triggered=bool(data.get("triggered", False)),
            cancelled=bool(data.get("cancelled", False)),
            notification_key=str(data.get("notification_key") or ""),
            created_at=str(data.get("created_at") or utc_now_iso()),
            updated_at=str(data.get("updated_at") or utc_now_iso()),
        )


@dataclass
class AILearningEvent:
    """Sự kiện phản hồi cục bộ phục vụ AI Learning."""

    id: str
    voucher_id: str
    product_name: str
    brand: str = ""
    category: str = "Khác"
    sale_price: int | None = None
    feedback_type: str = "FAVORITE"  # FAVORITE | NOT_INTERESTED | PURCHASED | SKIPPED
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BudgetEntry:
    """Ngân sách mua sắm theo tháng & danh mục."""

    id: str
    category: str
    monthly_limit: int
    spent_amount: int = 0
    period_ym: str = ""
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SecurityScanReport:
    """Kết quả kiểm tra rủi ro liên kết / nội dung tin nhắn."""

    risk_level: str  # LOW | MEDIUM | HIGH
    urls: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    allow_auto_open: bool = False
    disclaimer: str = (
        "Cảnh báo heuristic chỉ hỗ trợ phát hiện dấu hiệu rủi ro phổ biến, "
        "KHÔNG bảo đảm liên kết chắc chắn an toàn 100%."
    )


@dataclass
class RecommendationItem:
    """Đề xuất voucher kèm điểm cá nhân hóa và giải thích lý do rõ ràng."""

    voucher: VoucherItem
    score: float
    reasons: list[str] = field(default_factory=list)
    matches_wishlist: bool = False


@dataclass
class UpdateReleaseInfo:
    """Thông tin bản phát hành đọc từ GitHub Releases API chính thức."""

    current_version: str
    latest_version: str
    has_update: bool
    tag_name: str = ""
    release_name: str = ""
    changelog: str = ""
    published_at: str = ""
    asset_name: str = ""
    asset_url: str = ""
    expected_sha256: str = ""
    html_url: str = ""

