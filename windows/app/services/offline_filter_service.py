"""Bộ lọc Offline thông minh: từ khóa, từ đồng nghĩa, fuzzy matching, loại trừ, giá tiền, mã voucher, % giảm giá, URL."""

from __future__ import annotations

import difflib
import re
from typing import Any

from app.models.entities import AIAnalysisResult, ShoppingPreference, ZaloGroup
from app.utils.text_utils import (
    detect_brand,
    detect_platform,
    extract_discount_percent,
    extract_prices,
    extract_urls,
    extract_voucher_codes,
    norm_vi,
)

# Từ điển từ đồng nghĩa phục vụ nhận diện thông minh không phụ thuộc từ khóa cứng nhắc
SYNONYM_GROUPS: dict[str, list[str]] = {
    "giay dep": [
        "giay", "dep", "sneaker", "giay the thao", "giay chay bo", "sandal",
        "boot", "giay da", "giay nam", "giay nu", "running", "jordan", "af1",
        "air force", "ultraboost", "biti's", "ananas", "converse", "vans",
    ],
    "dau goi": [
        "dau goi", "dau xa", "cham soc toc", "duong toc", "toc", "shampoo",
        "conditioner", "clear", "dove", "pantene", "tresemme", "sunsilk",
        "head shoulders", "nguyen xuan", "cocoon",
    ],
    "quan ao": [
        "quan ao", "ao thun", "ao phong", "tshirt", "t-shirt", "tee",
        "ao khoac", "hoodie", "jacket", "bomber", "cardigan", "so mi",
        "quan jean", "jeans", "denim", "quan dai", "quan kaki", "quan short",
        "polo", "set do", "thoi trang",
    ],
}

# Tín hiệu cho biết tin nhắn thực sự là tin săn sale / voucher chứ không phải tán gẫu
VOUCHER_SIGNAL_WORDS = [
    "voucher", "ma giam", "giam gia", "sale", "flash sale", "san sale",
    "freeship", "hoan xu", "uu dai", "deal", "code", "nhap ma", "chot don",
    "chi con", "gia soc", "giam con", "giam sau", "off", "shopee", "lazada", "tiki",
]


def _word_match(needle_norm: str, haystack_norm: str) -> bool:
    if not needle_norm:
        return False
    return bool(re.search(r"(?<!\w)" + re.escape(needle_norm) + r"(?!\w)", haystack_norm))


def _fuzzy_match(needle_norm: str, tokens: list[str], threshold: float = 0.84) -> bool:
    """So khớp mờ theo từng từ/cụm n-gram để bắt lỗi chính tả hoặc viết tắt tiếng Việt."""
    if len(needle_norm) < 4:
        return False
    n_words = needle_norm.split()
    window = len(n_words)
    if window == 1:
        for tok in tokens:
            if len(tok) >= 4 and difflib.SequenceMatcher(None, needle_norm, tok).ratio() >= threshold:
                return True
    else:
        for i in range(max(0, len(tokens) - window + 1)):
            phrase = " ".join(tokens[i : i + window])
            if difflib.SequenceMatcher(None, needle_norm, phrase).ratio() >= threshold:
                return True
    return False


def _expand_synonyms(keyword_norm: str) -> list[str]:
    expanded = [keyword_norm]
    for group_key, syns in SYNONYM_GROUPS.items():
        if keyword_norm == group_key or keyword_norm in syns or any(s in keyword_norm for s in syns):
            for s in syns:
                if s not in expanded:
                    expanded.append(s)
    return expanded


def _infer_category(normed_text: str, prefs: list[ShoppingPreference]) -> str:
    for p in prefs:
        if p.category and p.category != "Khác":
            for kw in p.required_keywords:
                if _word_match(norm_vi(kw), normed_text):
                    return p.category
    if any(_word_match(s, normed_text) for s in SYNONYM_GROUPS["giay dep"]):
        return "Giày dép"
    if any(_word_match(s, normed_text) for s in SYNONYM_GROUPS["dau goi"]):
        return "Chăm sóc tóc"
    if any(_word_match(s, normed_text) for s in SYNONYM_GROUPS["quan ao"]):
        return "Quần áo"
    return "Khác"


class OfflineFilterService:
    """Công cụ phân tích và chấm điểm voucher hoàn toàn Offline, không cần Internet hay API Key."""

    def analyze(
        self,
        message: str,
        group: ZaloGroup | None,
        preferences: list[ShoppingPreference],
        fallback_keywords: list[str] | None = None,
    ) -> tuple[AIAnalysisResult, bool]:
        """
        Trả về (AIAnalysisResult, should_consult_ai).
        - Bộ lọc Offline luôn trả về kết quả cấu trúc đầy đủ để hoạt động độc lập khi mất mạng/hết hạn mức.
        - `should_consult_ai=True` nếu tin nhắn có tín hiệu voucher/sản phẩm liên quan hoặc mơ hồ cần Gemini xác nhận điều kiện phức tạp.
        """
        normed = norm_vi(message)
        tokens = re.findall(r"[a-z0-9]+", normed)

        urls = extract_urls(message)
        prices = sorted(extract_prices(message))
        discount_pct = extract_discount_percent(message)
        codes = extract_voucher_codes(message)
        platform = detect_platform(message, urls)
        brand = detect_brand(message)

        original_price: int | None = None
        sale_price: int | None = None
        if len(prices) >= 2:
            sale_price = prices[0]
            original_price = prices[-1]
            if discount_pct is None and original_price > sale_price > 0:
                discount_pct = int(round((1 - sale_price / original_price) * 100))
        elif len(prices) == 1:
            sale_price = prices[0]

        is_voucher_signal = bool(
            codes
            or discount_pct is not None
            or urls
            or any(sig in normed for sig in VOUCHER_SIGNAL_WORDS)
        )

        # Kiểm tra từ khóa loại trừ ở cấp nhóm trước
        group_excludes = [norm_vi(x) for x in (group.exclude_keywords if group else []) if x.strip()]
        for ex in group_excludes:
            if _word_match(ex, normed):
                return (
                    AIAnalysisResult(
                        is_relevant=False,
                        is_voucher=is_voucher_signal,
                        confidence=0.9,
                        category=_infer_category(normed, preferences),
                        brand=brand,
                        original_price=original_price,
                        sale_price=sale_price,
                        discount_percent=discount_pct,
                        voucher_code=codes[0] if codes else None,
                        platform=platform,
                        product_url=urls[0] if urls else None,
                        priority="LOW",
                        reason=f"Bị loại trừ bởi từ khóa nhóm: '{ex}'.",
                        analysis_method="OFFLINE",
                        score=0.0,
                    ),
                    False,
                )

        matched_keywords: list[str] = []
        best_score = 0.0
        best_reason = ""
        best_pref: ShoppingPreference | None = None
        needs_ai_disambiguation = False

        # Đánh giá từng nhu cầu mua sắm đang áp dụng
        active_prefs = [p for p in preferences if p.enabled and (not group or group.use_global_preferences)]
        for pref in active_prefs:
            pref_excludes = [norm_vi(x) for x in pref.exclude_keywords if x.strip()]
            if any(_word_match(ex, normed) for ex in pref_excludes):
                continue

            pref_score = 0.0
            pref_hits: list[str] = []
            # Từ khóa bắt buộc + từ khóa từ tên sản phẩm/thương hiệu/danh mục
            candidate_terms = list(pref.required_keywords)
            if pref.brand:
                candidate_terms.append(pref.brand)
            if pref.product_name:
                candidate_terms.append(pref.product_name)

            for term in candidate_terms:
                tn = norm_vi(term)
                if not tn:
                    continue
                if _word_match(tn, normed):
                    pref_score += 0.70
                    pref_hits.append(term)
                else:
                    # Mở rộng từ đồng nghĩa hoặc so khớp mờ
                    syns = _expand_synonyms(tn)
                    syn_hit = next((s for s in syns[1:] if _word_match(s, normed)), None)
                    if syn_hit:
                        pref_score += 0.65
                        pref_hits.append(f"{term}~{syn_hit}")
                    elif _fuzzy_match(tn, tokens):
                        pref_score += 0.22
                        pref_hits.append(f"{term}?")

            if not pref_hits:
                continue

            # Kiểm tra điều kiện thương hiệu, sàn, khoảng giá và mức giảm tối thiểu
            constraints_ok = True
            if pref.brand and norm_vi(pref.brand) not in normed:
                # Có thể nhắn chung sản phẩm mà không ghi rõ hãng hoặc ghi khác hãng -> hỏi AI nếu có tín hiệu
                constraints_ok = False
                needs_ai_disambiguation = True

            if pref.platform and platform and norm_vi(pref.platform) != norm_vi(platform):
                constraints_ok = False

            if pref.max_price is not None and sale_price is not None:
                if sale_price > pref.max_price:
                    constraints_ok = False
                else:
                    pref_score += 0.20
            elif pref.max_price is not None and sale_price is None:
                needs_ai_disambiguation = True

            if pref.min_price is not None and sale_price is not None:
                if sale_price < pref.min_price:
                    constraints_ok = False

            if pref.min_discount_percent is not None:
                if discount_pct is not None:
                    if discount_pct < pref.min_discount_percent:
                        constraints_ok = False
                    else:
                        pref_score += 0.15
                else:
                    needs_ai_disambiguation = True

            if is_voucher_signal:
                pref_score += 0.20

            if constraints_ok and pref_score > best_score:
                best_score = min(1.0, pref_score)
                matched_keywords = pref_hits
                best_pref = pref
                best_reason = f"Khớp nhu cầu '{pref.name}' ({', '.join(pref_hits[:4])})."

        # Kiểm tra từ khóa ưu tiên của nhóm và từ khóa dự phòng toàn cục
        extra_kws = list(group.priority_keywords if group else []) + list(fallback_keywords or [])
        for kw in extra_kws:
            kwn = norm_vi(kw)
            if not kwn:
                continue
            if _word_match(kwn, normed) or any(_word_match(s, normed) for s in _expand_synonyms(kwn)[1:]):
                if kw not in matched_keywords:
                    matched_keywords.append(kw)
                best_score = max(best_score, 0.70)
                if not best_reason:
                    best_reason = f"Khớp từ khóa theo dõi: '{kw}'."

        # Cũng kiểm tra nhu cầu tự nhiên của nhóm (custom_needs) nếu nhóm dùng nhu cầu riêng
        if group and not group.use_global_preferences and group.custom_needs.strip():
            needs_tokens = [norm_vi(w) for w in re.split(r"[,;\n]+", group.custom_needs) if w.strip()]
            hits = [w for w in needs_tokens if _word_match(w, normed) or _fuzzy_match(w, tokens)]
            if hits:
                best_score = max(best_score, min(0.85, 0.65 + 0.15 * len(hits) + (0.2 if is_voucher_signal else 0)))
                matched_keywords.extend(h for h in hits if h not in matched_keywords)
                if not best_reason:
                    best_reason = f"Khớp nhu cầu riêng của nhóm '{group.display_name}'."

        # Kiểm tra ngưỡng giá/giảm giá riêng của nhóm
        if group and best_score > 0:
            if group.max_price is not None and sale_price is not None and sale_price > group.max_price:
                best_score = 0.0
                best_reason = f"Giá {sale_price:,}đ vượt trần nhóm {group.max_price:,}đ."
            if group.min_discount_percent is not None and discount_pct is not None and discount_pct < group.min_discount_percent:
                best_score = 0.0
                best_reason = f"Giảm {discount_pct}% thấp hơn mức tối thiểu nhóm {group.min_discount_percent}%."

        is_relevant = best_score >= 0.45 and (is_voucher_signal or best_score >= 0.65)
        if not is_relevant and is_voucher_signal and (matched_keywords or len(message) >= 20):
            # Tin săn sale nhưng bộ lọc offline chưa chắc chắn -> đề xuất hỏi Gemini nếu bật AI
            needs_ai_disambiguation = True

        # Suy luận tên sản phẩm gọn gàng từ dòng đầu tiên hoặc câu đầu
        first_line = next((ln.strip() for ln in message.splitlines() if ln.strip()), message.strip())
        product_guess = best_pref.product_name if (best_pref and best_pref.product_name) else first_line[:90]
        category_guess = _infer_category(normed, active_prefs)
        priority = "HIGH" if best_score >= 0.78 else ("MEDIUM" if best_score >= 0.50 else "LOW")

        result = AIAnalysisResult(
            is_relevant=is_relevant,
            is_voucher=is_voucher_signal,
            confidence=round(min(0.95, max(0.15, best_score)), 2),
            product_name=product_guess if is_relevant or is_voucher_signal else None,
            category=category_guess,
            brand=brand,
            original_price=original_price,
            sale_price=sale_price,
            discount_percent=discount_pct,
            voucher_code=codes[0] if codes else None,
            platform=platform,
            expiry_date=None,
            product_url=urls[0] if urls else None,
            priority=priority,
            reason=best_reason or ("Phát hiện tín hiệu giảm giá nhưng chưa đủ điều kiện khớp." if is_voucher_signal else "Không liên quan nhu cầu mua sắm."),
            analysis_method="OFFLINE",
            matched_keywords=matched_keywords,
            score=round(best_score, 3),
        )
        should_consult_ai = not is_relevant and needs_ai_disambiguation and best_score > 0 and not (group and ((group.max_price is not None and sale_price is not None and sale_price > group.max_price) or (group.min_discount_percent is not None and discount_pct is not None and discount_pct < group.min_discount_percent)))
        return result, should_consult_ai
