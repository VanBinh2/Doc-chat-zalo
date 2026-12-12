package com.smartvoucher.ai.domain

import com.smartvoucher.ai.data.local.*
import org.json.JSONArray
import org.json.JSONObject
import java.net.IDN
import java.net.URI
import java.security.MessageDigest
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

data class PlatformPriceSummary(
    val platform: String,
    val bestPrice: Long,
    val avgPrice: Long,
    val sampleCount: Int
)

data class ProductPriceSummary(
    val canonicalKey: String,
    val displayName: String,
    val brand: String?,
    val category: String,
    val minPrice: Long,
    val maxPrice: Long,
    val avgPrice: Long,
    val latestPrice: Long,
    val isRecordLow: Boolean,
    val dropPercentFromAvg: Double,
    val sampleCount: Int,
    val platformSummaries: List<PlatformPriceSummary>,
    val historyPoints: List<PriceHistoryEntity>
)

data class WishlistMatchOutcome(
    val wishlistItem: WishlistItemEntity,
    val matchedVoucher: VoucherEntity,
    val reason: String,
    val isRecordLow: Boolean
)

data class SecurityScanReport(
    val targetUrl: String,
    val domain: String,
    val riskLevel: String, // SAFE | MEDIUM | HIGH
    val flags: List<String>,
    val recommendations: String,
    val blockedAutoOpen: Boolean,
    val disclaimer: String = "Cảnh báo heuristic cục bộ (không thay thế công cụ diệt virus chuyên sâu hoặc xác minh miền thời gian thực)."
)

data class RecommendationItem(
    val voucher: VoucherEntity,
    val score: Double,
    val reasons: List<String>
)

data class UpdateReleaseInfo(
    val currentVersion: String,
    val latestVersion: String,
    val hasUpdate: Boolean,
    val releaseName: String,
    val releaseUrl: String,
    val publishedAt: String,
    val changelog: String,
    val apkAssetUrl: String?,
    val apkAssetName: String?,
    val expectedSha256: String?
)

/** Bộ máy xử lý nghiệp vụ V7.0 Full Edition cho Android (Price Tracker, Wishlist, Security Scanner, AI Learning, Offline Assistant, SemVer Update). */
object V7Engines {

    private val OFFICIAL_ECOM_DOMAINS = listOf(
        "shopee.vn", "s.shopee.vn", "shope.ee", "shp.ee",
        "lazada.vn", "s.lazada.vn", "lzd.co",
        "tiki.vn", "sendo.vn", "tiktok.com", "vt.tiktok.com",
        "thegioididong.com", "dienmayxanh.com", "fptshop.com.vn"
    )

    private val SHORTENER_DOMAINS = setOf(
        "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
        "rebrand.ly", "cutt.ly", "rb.gy", "shorturl.at", "bom.so", "by.com.vn"
    )

    private val SUSPICIOUS_TLDS = setOf(
        "xyz", "top", "click", "loan", "tk", "gq", "ml", "cf", "ga", "zip", "mov", "work", "cfd"
    )

    private val PHISHING_KEYWORDS = listOf(
        "otp", "mat-khau", "matkhau", "password", "passcode", "pin-code",
        "verify-bank", "bank-login", "xac-minh-tai-khoan", "trung-thuong",
        "nhan-qua-mien-phi", "claim-prize", "signin-shopee", "login-lazada"
    )

    fun extractVariant(text: String): String? {
        val m = Regex(
            "(?i)\\b(\\d+(?:[.,]\\d+)?\\s*(?:ml|l|lít|lit|g|gr|gam|kg|mg|viên|vien|gói|goi|túi|tui|hộp|hop|chai)|size\\s*[a-z0-9]{1,4}|combo\\s*\\d+|set\\s*\\d+)\\b"
        ).find(text)
        return m?.value?.replace(Regex("\\s+"), " ")?.trim()
    }

    fun canonicalizeProductName(rawName: String, brand: String? = null): Pair<String, String> {
        var cleaned = rawName.trim()
        cleaned = cleaned.replace(Regex("https?://\\S+"), " ")
        cleaned = cleaned.replace(
            Regex("(?<![\\p{L}\\p{N}])(?i:mã|ma|code)\\s*[:\\-]?\\s*[A-Z0-9_-]{3,}(?![\\p{L}\\p{N}])"),
            " "
        )
        cleaned = cleaned.replace(
            Regex("(?iu)(?<![\\p{L}\\p{N}])(flash\\s*sale|săn\\s*sale|san\\s*sale|deal\\s*hot|giá\\s*sốc|gia\\s*soc|chỉ\\s*còn|chi\\s*con|giảm\\s*giá|giam\\s*gia|ưu\\s*đãi|uu\\s*dai|giảm|giam|còn|con|giá|gia|voucher|freeship|hot|sale|deal)(?![\\p{L}\\p{N}])"),
            " "
        )
        cleaned = cleaned.replace(Regex("\\d+(?:[.,]\\d+)?\\s*%"), " ")
        cleaned = cleaned.replace(Regex("\\d+(?:[.,]\\d{3})*(?:\\s*(?:k|tr|trieu|triệu|đ|d|vnd|vnđ))(?![\\p{L}\\p{N}])", RegexOption.IGNORE_CASE), " ")
        cleaned = cleaned.replace(Regex("[^\\p{L}\\p{N}\\s]"), " ").replace(Regex("\\s+"), " ").trim()
        val display = cleaned.ifBlank { rawName.trim().take(70) }.take(80)

        var norm = TextAndFilterEngine.normVi(display)
        if (!brand.isNullOrBlank()) {
            val bn = TextAndFilterEngine.normVi(brand)
            if (bn.isNotBlank() && bn !in norm) {
                norm = "$bn $norm".trim()
            }
        }
        val key = norm.split(" ").filter { it.length >= 2 }.take(6).joinToString("-")
            .ifBlank { TextAndFilterEngine.sha256(rawName).take(12) }
        return key to display
    }

    fun summarizePriceGroups(entries: List<PriceHistoryEntity>): List<ProductPriceSummary> {
        if (entries.isEmpty()) return emptyList()
        return entries.groupBy { it.canonicalKey }.values.map { list ->
            val sorted = list.sortedBy { it.recordedAt }
            val latest = sorted.last()
            val prices = sorted.map { it.salePrice }
            val minP = prices.minOrNull() ?: latest.salePrice
            val maxP = prices.maxOrNull() ?: latest.salePrice
            val avgP = prices.average().roundToInt().toLong()
            val dropPct = if (avgP > 0) ((avgP - latest.salePrice).toDouble() / avgP.toDouble()) * 100.0 else 0.0
            val platGroups = sorted.groupBy { it.platform?.ifBlank { "Khác" } ?: "Khác" }
                .map { (plat, items) ->
                    PlatformPriceSummary(
                        platform = plat,
                        bestPrice = items.minOf { it.salePrice },
                        avgPrice = items.map { it.salePrice }.average().roundToInt().toLong(),
                        sampleCount = items.size
                    )
                }.sortedBy { it.bestPrice }
            ProductPriceSummary(
                canonicalKey = latest.canonicalKey,
                displayName = latest.productName,
                brand = latest.brand,
                category = latest.category,
                minPrice = minP,
                maxPrice = maxP,
                avgPrice = avgP,
                latestPrice = latest.salePrice,
                isRecordLow = latest.salePrice <= minP,
                dropPercentFromAvg = dropPct,
                sampleCount = sorted.size,
                platformSummaries = platGroups,
                historyPoints = sorted
            )
        }.sortedByDescending { it.historyPoints.last().recordedAt }
    }

    fun matchWishlistItem(
        item: WishlistItemEntity,
        voucher: VoucherEntity,
        avgHistoryPrice: Long?,
        minHistoryPrice: Long?,
        dropAlertPercent: Int
    ): WishlistMatchOutcome? {
        val sale = voucher.salePrice ?: return null
        val itemNorm = TextAndFilterEngine.normVi(item.productName)
        val vNameNorm = TextAndFilterEngine.normVi(voucher.productName)
        val itemTokens = itemNorm.split(" ").filter { it.length >= 2 }
        if (itemTokens.isEmpty()) return null
        val hitCount = itemTokens.count { it in vNameNorm }
        val sameKey = item.canonicalKey.isNotBlank() && item.canonicalKey == canonicalizeProductName(voucher.productName, voucher.brand).first
        if (!sameKey && hitCount * 2 < itemTokens.size) return null

        if (!item.brand.isNullOrBlank() && !voucher.brand.isNullOrBlank()) {
            if (TextAndFilterEngine.normVi(item.brand) != TextAndFilterEngine.normVi(voucher.brand)) return null
        }
        if (!item.preferredPlatform.isNullOrBlank() && !voucher.platform.isNullOrBlank()) {
            if (TextAndFilterEngine.normVi(item.preferredPlatform) != TextAndFilterEngine.normVi(voucher.platform)) return null
        }
        if (item.maxPrice != null && sale > item.maxPrice) return null

        val isRecordLow = minHistoryPrice != null && sale <= minHistoryPrice
        val targetHit = item.targetPrice != null && sale <= item.targetPrice
        val dropHit = avgHistoryPrice != null && avgHistoryPrice > 0 &&
            ((avgHistoryPrice - sale).toDouble() / avgHistoryPrice.toDouble()) * 100.0 >= dropAlertPercent

        if (targetHit || isRecordLow || dropHit || item.maxPrice != null) {
            val reasons = mutableListOf<String>()
            if (targetHit) reasons.add("Đạt giá mục tiêu <= ${item.targetPrice}đ")
            if (isRecordLow) reasons.add("Giá thấp kỷ lục mới")
            if (dropHit && avgHistoryPrice != null) {
                val pct = (((avgHistoryPrice - sale).toDouble() / avgHistoryPrice.toDouble()) * 100.0).roundToInt()
                reasons.add("Giảm $pct% so với giá trung bình")
            }
            if (reasons.isEmpty() && item.maxPrice != null) reasons.add("Dưới mức giá trần ${item.maxPrice}đ")
            return WishlistMatchOutcome(
                wishlistItem = item,
                matchedVoucher = voucher,
                reason = reasons.joinToString(" • "),
                isRecordLow = isRecordLow
            )
        }
        return null
    }

    fun scanUrl(rawUrl: String): SecurityScanReport {
        val trimmed = rawUrl.trim()
        val flags = mutableListOf<String>()
        var score = 0

        if (trimmed.isBlank()) {
            return SecurityScanReport(
                targetUrl = rawUrl,
                domain = "",
                riskLevel = "HIGH",
                flags = listOf("Liên kết trống hoặc không hợp lệ"),
                recommendations = "Không mở liên kết trống.",
                blockedAutoOpen = true
            )
        }

        if (trimmed.startsWith("hxxp://", ignoreCase = true) || trimmed.startsWith("hxxps://", ignoreCase = true)) {
            flags.add("Định dạng giao thức bị làm xáo trộn (hxxp)")
            score += 4
        }

        val normalizedScheme = when {
            trimmed.startsWith("http://", true) || trimmed.startsWith("https://", true) -> trimmed
            else -> "https://$trimmed"
        }

        val uri = try {
            URI(normalizedScheme)
        } catch (_: Exception) {
            return SecurityScanReport(
                targetUrl = trimmed,
                domain = "",
                riskLevel = "HIGH",
                flags = listOf("URL sai cú pháp RFC / chứa ký tự điều khiển nguy hiểm"),
                recommendations = "Không truy cập URL bị lỗi cấu trúc.",
                blockedAutoOpen = true
            )
        }

        val scheme = (uri.scheme ?: "").lowercase(Locale.ROOT)
        if (scheme == "http") {
            flags.add("Kết nối HTTP không mã hóa HTTPS")
            score += 2
        } else if (scheme !in listOf("https", "http")) {
            flags.add("Giao thức không phải HTTP/HTTPS ($scheme)")
            score += 4
        }

        if (!uri.userInfo.isNullOrBlank() || "@" in (uri.authority ?: "")) {
            flags.add("Chứa thông tin xác thực @ trong tên miền (kỹ thuật giả mạo host)")
            score += 4
        }

        val rawHost = (uri.host ?: "").lowercase(Locale.ROOT).trimEnd('.')
        if (rawHost.isBlank()) {
            flags.add("Không trích xuất được tên miền hợp lệ")
            score += 4
        }

        if (Regex("^\\d{1,3}(?:\\.\\d{1,3}){3}$").matches(rawHost) || ":" in rawHost) {
            flags.add("Dùng địa chỉ IP trực tiếp thay cho tên miền")
            score += 4
        }

        if (rawHost in SHORTENER_DOMAINS) {
            flags.add("Liên kết rút gọn che giấu đích đến ($rawHost)")
            score += 2
        }

        if (rawHost.contains("xn--")) {
            flags.add("Tên miền Punycode (xn--) có nguy cơ homograph giả mạo")
            score += 3
        }

        val asciiHost = runCatching { IDN.toASCII(rawHost) }.getOrDefault(rawHost)
        if (asciiHost.contains("xn--") && !rawHost.contains("xn--")) {
            flags.add("Ký tự Unicode đa bảng chữ cái (nguy cơ homograph IDN)")
            score += 3
        }

        val tld = rawHost.substringAfterLast('.', "")
        if (tld in SUSPICIOUS_TLDS) {
            flags.add("Tên miền cấp cao (.$tld) thường bị lạm dụng cho lừa đảo")
            score += 2
        }

        // Kiểm tra typosquatting / lookalike với các sàn TMĐT phổ biến
        if (rawHost.isNotBlank() && rawHost !in OFFICIAL_ECOM_DOMAINS &&
            OFFICIAL_ECOM_DOMAINS.none { rawHost.endsWith(".$it") }
        ) {
            val basePart = rawHost.removePrefix("www.")
            for (official in OFFICIAL_ECOM_DOMAINS) {
                val dist = levenshtein(basePart, official)
                if (dist in 1..2 && basePart.length >= 6) {
                    flags.add("Tên miền gần giống '$official' (nghi typosquatting, sai khác $dist ký tự)")
                    score += 4
                    break
                }
            }
        }

        val lowerFull = TextAndFilterEngine.normVi(trimmed)
        val matchedPhish = PHISHING_KEYWORDS.filter { it in lowerFull }
        if (matchedPhish.isNotEmpty()) {
            flags.add("Chứa từ khóa nhạy cảm lừa đảo/OTP: ${matchedPhish.joinToString(", ")}")
            score += 3
        }

        val riskLevel = when {
            score >= 4 -> "HIGH"
            score >= 2 -> "MEDIUM"
            else -> "SAFE"
        }

        val recommendations = when (riskLevel) {
            "HIGH" -> "Rủi ro cao: KHÓA tự động mở link. Kiểm tra kỹ nguồn gửi trước khi thao tác."
            "MEDIUM" -> "Cảnh báo trung bình: Xác nhận lại tên miền gốc trước khi mở."
            else -> "Không phát hiện dấu hiệu lừa đảo heuristic cơ bản."
        }

        return SecurityScanReport(
            targetUrl = trimmed,
            domain = rawHost,
            riskLevel = riskLevel,
            flags = if (flags.isEmpty()) listOf("HTTPS / cấu trúc tên miền hợp lệ theo kiểm tra heuristic") else flags,
            recommendations = recommendations,
            blockedAutoOpen = riskLevel != "SAFE"
        )
    }

    fun recommendVouchers(
        vouchers: List<VoucherEntity>,
        events: List<AiLearningEventEntity>,
        settings: AppSettingsState
    ): List<RecommendationItem> {
        if (vouchers.isEmpty()) return emptyList()
        if (!settings.aiLearningEnabled) {
            return vouchers.sortedByDescending { it.matchScore }.map {
                RecommendationItem(it, it.matchScore, listOf("Xếp hạng theo điểm khớp nhu cầu cơ bản (AI Learning đang tắt)"))
            }
        }

        val brandScores = mutableMapOf<String, Double>()
        val categoryScores = mutableMapOf<String, Double>()
        val platformScores = mutableMapOf<String, Double>()
        val negativeKeys = mutableSetOf<String>()
        val sweetPrices = mutableListOf<Long>()

        for (ev in events) {
            val delta = when (ev.action) {
                "PURCHASED" -> 2.0
                "FAVORITE" -> 1.4
                "NOT_INTERESTED" -> -2.0
                "SKIPPED" -> -0.6
                else -> ev.weightDelta
            }
            if (ev.action == "NOT_INTERESTED" && ev.canonicalKey.isNotBlank()) {
                negativeKeys.add(ev.canonicalKey)
            }
            ev.brand?.takeIf { it.isNotBlank() }?.let { b ->
                val key = TextAndFilterEngine.normVi(b)
                brandScores[key] = (brandScores[key] ?: 0.0) + delta
            }
            if (ev.category.isNotBlank()) {
                categoryScores[ev.category] = (categoryScores[ev.category] ?: 0.0) + delta
            }
            ev.platform?.takeIf { it.isNotBlank() }?.let { p ->
                platformScores[p] = (platformScores[p] ?: 0.0) + delta
            }
            if (ev.action in listOf("PURCHASED", "FAVORITE") && ev.salePrice != null && ev.salePrice > 0) {
                sweetPrices.add(ev.salePrice)
            }
        }
        val avgSweetPrice = if (sweetPrices.isNotEmpty()) sweetPrices.average() else null

        val wSum = (settings.weightBrand + settings.weightCategory + settings.weightPrice + settings.weightFeedback).coerceAtLeast(0.01)
        val wb = settings.weightBrand / wSum
        val wc = settings.weightCategory / wSum
        val wp = settings.weightPrice / wSum
        val wf = settings.weightFeedback / wSum

        return vouchers.map { v ->
            val reasons = mutableListOf<String>()
            val cKey = canonicalizeProductName(v.productName, v.brand).first
            var score = v.matchScore * 0.4

            val bScore = v.brand?.let { brandScores[TextAndFilterEngine.normVi(it)] } ?: 0.0
            if (bScore > 0) {
                score += min(1.0, bScore / 4.0) * wb
                reasons.add("Thương hiệu ${v.brand} thường được bạn quan tâm (+${"%.2f".format(bScore)})")
            }

            val cScore = categoryScores[v.category] ?: 0.0
            if (cScore > 0) {
                score += min(1.0, cScore / 5.0) * wc
                reasons.add("Danh mục ${v.category} phù hợp thói quen săn sale")
            }

            if (avgSweetPrice != null && v.salePrice != null && avgSweetPrice > 0) {
                val closeness = 1.0 - min(1.0, abs(v.salePrice - avgSweetPrice) / avgSweetPrice)
                score += closeness * wp
                if (closeness >= 0.6) reasons.add("Tầm giá sát mức bạn thường chọn")
            } else if ((v.discountPercent ?: 0) >= 30) {
                score += 0.65 * wp
                reasons.add("Giảm sâu ${v.discountPercent}%")
            }

            val pScore = v.platform?.let { platformScores[it] } ?: 0.0
            if (pScore > 0) {
                score += min(1.0, pScore / 4.0) * wf
                reasons.add("Sàn ${v.platform} hay được chọn")
            }

            if (cKey in negativeKeys) {
                score -= 0.45
                reasons.add("Đã đánh dấu không quan tâm sản phẩm tương tự trước đây")
            }

            if (reasons.isEmpty()) reasons.add("Phù hợp theo điểm lọc cơ bản (${"%.2f".format(v.matchScore)})")
            RecommendationItem(v, score.coerceIn(0.0, 2.0), reasons)
        }.sortedByDescending { it.score }
    }

    fun answerShoppingAssistantOffline(
        question: String,
        vouchers: List<VoucherEntity>,
        wishlist: List<WishlistItemEntity>,
        budgets: List<BudgetEntity>,
        priceHistory: List<PriceHistoryEntity>
    ): String {
        val qNorm = TextAndFilterEngine.normVi(question)
        val tokens = qNorm.split(" ").filter { it.length >= 2 }
        val sb = StringBuilder()

        val matchedVouchers = vouchers.filter { v ->
            val hay = TextAndFilterEngine.normVi("${v.productName} ${v.brand.orEmpty()} ${v.category} ${v.platform.orEmpty()}")
            tokens.isEmpty() || tokens.any { it in hay }
        }.sortedBy { it.salePrice ?: Long.MAX_VALUE }.take(5)

        sb.appendLine("[Trợ lý Offline - Dữ liệu thật trên thiết bị]")
        if (matchedVouchers.isNotEmpty()) {
            sb.appendLine("Voucher phù hợp liên quan:")
            for (v in matchedVouchers) {
                val priceStr = v.salePrice?.let { "%,d đ".format(it).replace(',', '.') } ?: "Chưa rõ giá"
                val discStr = v.discountPercent?.let { " (-$it%)" } ?: ""
                val codeStr = v.voucherCode?.let { " | Mã: $it" } ?: ""
                sb.appendLine("- ${v.productName}: $priceStr$discStr [${v.platform ?: "N/A"}]$codeStr")
            }
        } else {
            sb.appendLine("Chưa tìm thấy voucher nào khớp câu hỏi trong SQLite cục bộ.")
        }

        if ("ngan sach" in qNorm || "chi tieu" in qNorm || "budget" in qNorm || budgets.isNotEmpty()) {
            if (budgets.isNotEmpty()) {
                sb.appendLine("\nNgân sách tháng hiện tại:")
                for (b in budgets.take(4)) {
                    val pct = if (b.monthlyLimit > 0) (b.spentEstimate * 100L / b.monthlyLimit) else 0L
                    sb.appendLine("- ${b.category} (${b.periodMonth}): đã dùng ${b.spentEstimate}đ / ${b.monthlyLimit}đ ($pct%)")
                }
            }
        }

        if ("wishlist" in qNorm || "yeu thich" in qNorm || "theo doi" in qNorm) {
            if (wishlist.isNotEmpty()) {
                sb.appendLine("\nWishlist đang theo dõi (${wishlist.size} mục):")
                wishlist.take(4).forEach { w ->
                    sb.appendLine("- ${w.productName}: mục tiêu ${w.targetPrice ?: w.maxPrice ?: 0}đ")
                }
            }
        }

        if (priceHistory.isNotEmpty()) {
            val summaries = summarizePriceGroups(priceHistory).take(3)
            sb.appendLine("\nMốc giá ghi nhận gần đây:")
            summaries.forEach { s ->
                sb.appendLine("- ${s.displayName}: thấp nhất ${s.minPrice}đ | TB ${s.avgPrice}đ | mới nhất ${s.latestPrice}đ")
            }
        }
        return sb.toString().trim()
    }

    fun compareSemVer(latest: String, current: String): Int {
        fun parse(v: String): List<Int> =
            v.trim().removePrefix("v").removePrefix("V").substringBefore("-")
                .split(".").map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
        val a = parse(latest)
        val b = parse(current)
        val n = max(a.size, b.size)
        for (i in 0 until n) {
            val av = a.getOrElse(i) { 0 }
            val bv = b.getOrElse(i) { 0 }
            if (av != bv) return av.compareTo(bv)
        }
        return 0
    }

    fun parseGitHubRelease(jsonStr: String, currentVersion: String): UpdateReleaseInfo {
        val root = JSONObject(jsonStr)
        val tag = root.optString("tag_name").removePrefix("v").removePrefix("V").ifBlank { currentVersion }
        val name = root.optString("name").ifBlank { "v$tag" }
        val htmlUrl = root.optString("html_url")
        val body = root.optString("body")
        val published = root.optString("published_at")
        val assets = root.optJSONArray("assets") ?: JSONArray()

        var apkUrl: String? = null
        var apkName: String? = null
        var assetDigest: String? = null

        for (i in 0 until assets.length()) {
            val a = assets.getJSONObject(i)
            val aName = a.optString("name")
            if (aName.endsWith(".apk", ignoreCase = true)) {
                apkUrl = a.optString("browser_download_url")
                apkName = aName
                val digest = a.optString("digest")
                if (digest.startsWith("sha256:")) {
                    assetDigest = digest.removePrefix("sha256:").trim().lowercase(Locale.ROOT)
                }
                break
            }
        }

        if (assetDigest == null && apkName != null && body.isNotBlank()) {
            val m = Regex("([0-9a-fA-F]{64})\\s+\\*?${Regex.escape(apkName)}").find(body)
            if (m != null) assetDigest = m.groupValues[1].lowercase(Locale.ROOT)
        }

        return UpdateReleaseInfo(
            currentVersion = currentVersion,
            latestVersion = tag,
            hasUpdate = compareSemVer(tag, currentVersion) > 0,
            releaseName = name,
            releaseUrl = htmlUrl,
            publishedAt = published,
            changelog = body.ifBlank { "Không có ghi chú phát hành." },
            apkAssetUrl = apkUrl,
            apkAssetName = apkName,
            expectedSha256 = assetDigest
        )
    }

    fun verifySha256(data: ByteArray, expectedHex: String): Boolean {
        if (!expectedHex.matches(Regex("[0-9a-fA-F]{64}"))) return false
        val actual = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }
        return actual.equals(expectedHex, ignoreCase = true)
    }

    private fun levenshtein(a: String, b: String): Int {
        val dp = Array(a.length + 1) { IntArray(b.length + 1) }
        for (i in 0..a.length) dp[i][0] = i
        for (j in 0..b.length) dp[0][j] = j
        for (i in 1..a.length) {
            for (j in 1..b.length) {
                val cost = if (a[i - 1] == b[j - 1]) 0 else 1
                dp[i][j] = minOf(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
            }
        }
        return dp[a.length][b.length]
    }
}
