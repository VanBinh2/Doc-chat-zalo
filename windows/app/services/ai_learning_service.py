"""Hệ thống AI Learning cục bộ: học sở thích từ phản hồi người dùng, tính điểm & giải thích lý do."""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Any

from app.models.entities import (
    AILearningEvent,
    RecommendationItem,
    ShoppingPreference,
    VoucherItem,
    WishlistItem,
)
from app.repositories.repositories import PreferenceRepository, SettingsRepository
from app.repositories.v7_repositories import AILearningRepository, BudgetRepository, WishlistRepository
from app.services.price_tracker_service import detect_brand, voucher_matches_wishlist
from app.utils.text_utils import norm_vi

VALID_FEEDBACK = ("FAVORITE", "NOT_INTERESTED", "PURCHASED", "SKIPPED")


class AILearningService:
    """Học sở thích hoàn toàn cục bộ (không cần train trên server, cho phép chỉnh trọng số & xóa lịch sử)."""

    def __init__(
        self,
        learning_repo: AILearningRepository,
        pref_repo: PreferenceRepository,
        wishlist_repo: WishlistRepository,
        budget_repo: BudgetRepository,
        settings_repo: SettingsRepository,
    ) -> None:
        self.learning_repo = learning_repo
        self.pref_repo = pref_repo
        self.wishlist_repo = wishlist_repo
        self.budget_repo = budget_repo
        self.settings_repo = settings_repo

    def record_feedback(self, voucher: VoucherItem, feedback_type: str) -> AILearningEvent:
        fb = feedback_type.upper().strip()
        if fb not in VALID_FEEDBACK:
            raise ValueError(f"Phản hồi không hợp lệ: {feedback_type}")
        brand = detect_brand(voucher.product_name, voucher.brand)
        ev = self.learning_repo.record_event(
            AILearningEvent(
                id=f"lrn-{uuid.uuid4().hex[:10]}",
                voucher_id=voucher.id,
                product_name=voucher.product_name,
                brand=brand,
                category=voucher.category or "Khác",
                sale_price=voucher.sale_price,
                feedback_type=fb,
            )
        )
        if fb == "PURCHASED" and voucher.sale_price and voucher.sale_price > 0:
            self.budget_repo.add_spend(voucher.category or "Khác", int(voucher.sale_price))
        return ev

    def get_profile_summary(self) -> dict[str, Any]:
        events = self.learning_repo.list_events(limit=500)
        pos_brands: Counter[str] = Counter()
        neg_brands: Counter[str] = Counter()
        pos_cats: Counter[str] = Counter()
        neg_cats: Counter[str] = Counter()
        pos_prices: list[int] = []
        counts: Counter[str] = Counter()

        for ev in events:
            counts[ev.feedback_type] += 1
            b = norm_vi(ev.brand)
            c = norm_vi(ev.category)
            if ev.feedback_type in ("FAVORITE", "PURCHASED"):
                w = 2 if ev.feedback_type == "PURCHASED" else 1
                if b:
                    pos_brands[b] += w
                if c and c != "khac":
                    pos_cats[c] += w
                if ev.sale_price and ev.sale_price > 0:
                    pos_prices.append(int(ev.sale_price))
            elif ev.feedback_type in ("NOT_INTERESTED", "SKIPPED"):
                if b:
                    neg_brands[b] += 1
                if c and c != "khac":
                    neg_cats[c] += 1

        avg_price = int(round(sum(pos_prices) / len(pos_prices))) if pos_prices else None
        return {
            "total_events": len(events),
            "counts": dict(counts),
            "favorite_brands": pos_brands.most_common(6),
            "disliked_brands": neg_brands.most_common(6),
            "favorite_categories": pos_cats.most_common(6),
            "disliked_categories": neg_cats.most_common(6),
            "typical_price_min": min(pos_prices) if pos_prices else None,
            "typical_price_max": max(pos_prices) if pos_prices else None,
            "typical_price_avg": avg_price,
        }

    def recommend(self, vouchers: list[VoucherItem], limit: int = 30) -> list[RecommendationItem]:
        settings = self.settings_repo.get_all()
        enabled = bool(settings.get("ai_learning_enabled", True))
        w_brand = float(settings.get("weight_brand", 0.30))
        w_cat = float(settings.get("weight_category", 0.25))
        w_price = float(settings.get("weight_price", 0.25))
        w_fb = float(settings.get("weight_feedback", 0.20))

        prefs: list[ShoppingPreference] = [p for p in self.pref_repo.list_all() if p.enabled]
        wishes: list[WishlistItem] = self.wishlist_repo.list_enabled()
        profile = self.get_profile_summary() if enabled else {}
        fav_brands = dict(profile.get("favorite_brands") or [])
        bad_brands = dict(profile.get("disliked_brands") or [])
        fav_cats = dict(profile.get("favorite_categories") or [])
        bad_cats = dict(profile.get("disliked_categories") or [])
        p_min = profile.get("typical_price_min")
        p_max = profile.get("typical_price_max")

        results: list[RecommendationItem] = []
        for v in vouchers:
            score = round(0.35 * v.match_score, 4)
            reasons: list[str] = []
            matches_wish = False

            v_brand = norm_vi(detect_brand(v.product_name, v.brand))
            v_cat = norm_vi(v.category)

            # 1. Khớp Wishlist ưu tiên cao nhất
            for w in wishes:
                ok, w_reasons = voucher_matches_wishlist(v, w)
                if ok:
                    matches_wish = True
                    score += 0.45
                    reasons.extend(w_reasons)
                    break

            # 2. Khớp nhu cầu mua sắm cấu hình
            for p in prefs:
                if p.brand and norm_vi(p.brand) in norm_vi(f"{v.product_name} {v.brand or ''}"):
                    score += w_brand * 0.6
                    reasons.append(f"Hợp thương hiệu nhu cầu '{p.brand}'")
                    break
                if p.category and norm_vi(p.category) == v_cat:
                    score += w_cat * 0.5
                    reasons.append(f"Hợp danh mục nhu cầu '{p.category}'")
                    break

            # 3. Điểm từ lịch sử AI Learning cục bộ (nếu bật cá nhân hóa)
            if enabled:
                if v_brand and v_brand in fav_brands:
                    score += w_brand
                    reasons.append(f"Bạn từng quan tâm thương hiệu {v_brand.title()}")
                elif v_brand and v_brand in bad_brands:
                    score -= w_brand * 0.8
                    reasons.append(f"Giảm ưu tiên do bạn từng bỏ qua {v_brand.title()}")

                if v_cat and v_cat in fav_cats:
                    score += w_cat
                    reasons.append(f"Bạn thường thích danh mục '{v.category}'")
                elif v_cat and v_cat in bad_cats:
                    score -= w_cat * 0.6

                if v.sale_price and p_min and p_max:
                    margin = max(50_000, int((p_max - p_min) * 0.25))
                    if (p_min - margin) <= v.sale_price <= (p_max + margin):
                        score += w_price
                        reasons.append(f"Nằm trong khoảng giá hay mua ({p_min:,}đ–{p_max:,}đ)")

                if v.is_favorite:
                    score += w_fb
                    reasons.append("Đã nằm trong mục Yêu thích")
            else:
                reasons.append("Cá nhân hóa đang tắt (xếp hạng theo độ khớp nhu cầu & điểm lọc)")

            if not reasons:
                reasons.append(v.reason or f"Độ khớp bộ lọc {v.match_score:.2f}")

            results.append(
                RecommendationItem(
                    voucher=v,
                    score=round(max(0.0, min(1.5, score)), 3),
                    reasons=list(dict.fromkeys(reasons))[:4],
                    matches_wishlist=matches_wish,
                )
            )

        results.sort(key=lambda item: (item.matches_wishlist, item.score, item.voucher.received_at), reverse=True)
        return results[:limit]

    def clear_history(self) -> None:
        self.learning_repo.clear_all()
