package com.smartvoucher.ai.domain

import com.smartvoucher.ai.data.local.ShoppingPreferenceEntity
import com.smartvoucher.ai.data.local.ZaloGroupEntity
import org.json.JSONArray
import java.security.MessageDigest
import java.text.Normalizer
import java.time.Instant
import java.util.Locale
import java.util.UUID
import kotlin.math.max
import kotlin.math.roundToInt

data class AnalysisOutput(
    val isRelevant: Boolean,
    val isVoucher: Boolean,
    val confidence: Double,
    val productName: String? = null,
    val category: String = "Khác",
    val brand: String? = null,
    val originalPrice: Long? = null,
    val salePrice: Long? = null,
    val discountPercent: Int? = null,
    val voucherCode: String? = null,
    val platform: String? = null,
    val expiryDate: String? = null,
    val productUrl: String? = null,
    val priority: String = "MEDIUM",
    val reason: String = "",
    val analysisMethod: String = "OFFLINE",
    val score: Double = 0.0
)

/** Công cụ xử lý văn bản tiếng Việt và Bộ lọc Offline toàn diện trên Android. */
object TextAndFilterEngine {

    private val SYNONYM_GROUPS: Map<String, List<String>> = mapOf(
        "giay dep" to listOf(
            "giay", "dep", "sneaker", "giay the thao", "giay chay bo", "sandal",
            "boot", "giay da", "giay nam", "giay nu", "running", "jordan", "af1",
            "biti's", "ananas", "converse", "vans"
        ),
        "dau goi" to listOf(
            "dau goi", "dau xa", "cham soc toc", "duong toc", "toc", "shampoo",
            "conditioner", "clear", "dove", "pantene", "tresemme", "sunsilk",
            "nguyen xuan", "cocoon"
        ),
        "quan ao" to listOf(
            "quan ao", "ao thun", "ao phong", "tshirt", "t-shirt", "tee",
            "ao khoac", "hoodie", "jacket", "bomber", "cardigan", "so mi",
            "quan jean", "jeans", "denim", "quan dai", "quan kaki", "polo"
        )
    )

    private val VOUCHER_SIGNALS = listOf(
        "voucher", "ma giam", "giam gia", "sale", "flash sale", "san sale",
        "freeship", "hoan xu", "uu dai", "deal", "code", "nhap ma",
        "chi con", "gia soc", "giam con", "shopee", "lazada", "tiki"
    )

    private val KNOWN_BRANDS = listOf(
        "Adidas", "Nike", "Puma", "Converse", "Vans", "New Balance", "Biti's",
        "Clear", "Dove", "Pantene", "Sunsilk", "Tresemme", "Cocoon",
        "Uniqlo", "Coolmate", "Routine", "Yody", "Canifa", "Levi's"
    )

    private val NON_VOUCHER_UPPER = setOf(
        "ZALO", "SHOPEE", "LAZADA", "TIKI", "TIKTOK", "SENDO", "SALE", "FLASH",
        "HOT", "DEAL", "FREE", "SHIP", "FREESHIP", "VOUCHER", "HTTP", "HTTPS",
        "LINK", "MUA", "NGAY", "GIAM", "GIA", "FULL", "SIZE", "NEW", "VND", "HIGH", "MEDIUM", "LOW"
    )

    fun normVi(input: String): String {
        if (input.isBlank()) return ""
        val replaced = input.lowercase(Locale.ROOT).replace('đ', 'd')
        val nfd = Normalizer.normalize(replaced, Normalizer.Form.NFD)
        return nfd.replace(Regex("\\p{M}+"), "").replace(Regex("\\s+"), " ").trim()
    }

    fun normalizeNfc(input: String): String {
        return Normalizer.normalize(input, Normalizer.Form.NFC).replace(Regex("[ \\t]+"), " ").trim()
    }

    fun sha256(input: String): String {
        val bytes = MessageDigest.getInstance("SHA-256").digest(input.toByteArray(Charsets.UTF_8))
        return bytes.joinToString("") { "%02x".format(it) }
    }

    fun redactPii(text: String): String {
        var out = text.replace(Regex("(?<!\\d)(?:\\+?84|0)(?:3|5|7|8|9)\\d{8}(?!\\d)"), "[SĐT]")
        out = out.replace(Regex("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}"), "[EMAIL]")
        return out
    }

    fun sanitizeSecrets(text: String, secrets: List<String> = emptyList()): String {
        var out = redactPii(text)
        for (sec in secrets) {
            if (sec.length >= 4) {
                out = out.replace(sec, "[REDACTED]")
            }
        }
        out = out.replace(Regex("AIza[0-9A-Za-z\\-_]{20,}"), "[REDACTED_KEY]")
        out = out.replace(Regex("(?i)(key|password|refresh_token|id_token)=([^&\\s\"']+)"), "$1=[REDACTED]")
        return out
    }

    fun computeOperatingMode(
        aiEnabled: Boolean,
        hasGeminiKey: Boolean,
        firebaseEnabled: Boolean,
        firebaseSignedIn: Boolean
    ): String {
        val gemOn = aiEnabled && hasGeminiKey
        val fbOn = firebaseEnabled && firebaseSignedIn
        return when {
            gemOn && fbOn -> "FULL"
            gemOn -> "GEMINI"
            fbOn -> "FIREBASE"
            else -> "OFFLINE"
        }
    }

    data class FirebaseConfigSnippet(
        val projectId: String,
        val webApiKey: String,
        val appId: String,
        val authDomain: String
    )

    /** Phân tích an toàn chuỗi JSON hoặc `const firebaseConfig = { ... };` không dùng eval. */
    fun parseFirebaseConfigSnippet(raw: String): FirebaseConfigSnippet? {
        val text = raw.trim()
        if (text.isBlank()) return null
        val noComments = text
            .replace(Regex("/\\*.*?\\*/", RegexOption.DOT_MATCHES_ALL), "")
            .replace(Regex("(^|[\\s;])//[^\\n\\r]*", RegexOption.MULTILINE), "$1")
        val start = noComments.indexOf('{')
        val end = noComments.lastIndexOf('}')
        if (start == -1 || end <= start) return null
        val block = noComments.substring(start, end + 1)

        fun extractField(vararg keys: String): String {
            for (k in keys) {
                val m = Regex("""["']?${Regex.escape(k)}["']?\s*:\s*["']([^"']+)["']""").find(block)
                if (m != null) return m.groupValues[1].trim()
            }
            return ""
        }

        val pid = extractField("projectId", "firebase_project_id")
        val key = extractField("apiKey", "firebase_web_api_key")
        if (pid.isBlank() && key.isBlank()) return null
        val appId = extractField("appId", "firebase_app_id")
        val authDomain = extractField("authDomain", "firebase_auth_domain")
            .ifBlank { if (pid.isNotBlank()) "$pid.firebaseapp.com" else "" }
        return FirebaseConfigSnippet(
            projectId = pid,
            webApiKey = key,
            appId = appId,
            authDomain = authDomain
        )
    }

    fun extractUrls(text: String): List<String> {
        return Regex("https?://[^\\s<>\\]\"')]+").findAll(text)
            .map { it.value.trimEnd('.', ',', ';', ':', '!', '?') }
            .toList()
    }

    fun detectPlatform(text: String, urls: List<String> = emptyList()): String? {
        val combined = normVi("$text ${urls.joinToString(" ")}")
        return when {
            listOf("shopee", "shope.ee", "shp.ee", "s.shopee.vn").any { it in combined } -> "Shopee"
            listOf("lazada", "s.lazada.vn", "lzd.co").any { it in combined } -> "Lazada"
            listOf("tiki", "tiki.vn").any { it in combined } -> "Tiki"
            listOf("tiktok", "tiktokshop", "vt.tiktok.com").any { it in combined } -> "TikTok Shop"
            listOf("sendo", "sendo.vn").any { it in combined } -> "Sendo"
            else -> null
        }
    }

    fun detectBrand(text: String): String? {
        val normed = normVi(text)
        return KNOWN_BRANDS.firstOrNull { b ->
            val bn = normVi(b)
            Regex("(?<!\\w)${Regex.escape(bn)}(?!\\w)").containsMatchIn(normed)
        }
    }

    fun extractPrices(text: String): List<Long> {
        val pat = Regex(
            "(?<![A-Za-z0-9])(\\d{1,3}(?:[.,]\\d{3})+|\\d+(?:[.,]\\d{1,2})?)\\s*" +
                "(triệu|trieu|tr|củ|cu|nghìn|nghin|ngàn|ngan|k|vnđ|vnd|đ|d)\\b",
            RegexOption.IGNORE_CASE
        )
        val out = mutableListOf<Long>()
        for (m in pat.findAll(text)) {
            val rawNum = m.groupValues[1].trim()
            val unit = normVi(m.groupValues[2])
            val valLong: Long? = if (Regex("\\d{1,3}(?:[.,]\\d{3})+").matches(rawNum)) {
                rawNum.replace(".", "").replace(",", "").toLongOrNull()
            } else {
                val f = rawNum.replace(",", ".").toDoubleOrNull()
                if (f == null) null else when (unit) {
                    "tr", "trieu", "cu" -> (f * 1_000_000.0).roundToInt().toLong()
                    "k", "nghin", "ngan" -> (f * 1_000.0).roundToInt().toLong()
                    else -> f.roundToInt().toLong()
                }
            }
            if (valLong != null) {
                var finalVal = valLong
                if (unit in listOf("tr", "trieu", "cu") && finalVal < 10_000L) finalVal *= 1_000_000L
                if (unit in listOf("k", "nghin", "ngan") && finalVal < 10_000L) finalVal *= 1_000L
                if (finalVal in 1_000L..500_000_000L) out.add(finalVal)
            }
        }
        return out
    }

    fun extractDiscountPercent(text: String): Int? {
        val patterns = listOf(
            Regex("(?:giảm|giam|sale|off|ưu\\s*đãi|uu\\s*dai|từ|tu)\\s*[:\\-]?\\s*(\\d{1,2})\\s*%", RegexOption.IGNORE_CASE),
            Regex("-\\s*(\\d{1,2})\\s*%"),
            Regex("(\\d{1,2})\\s*%")
        )
        for (pat in patterns) {
            for (m in pat.findAll(text)) {
                val pct = m.groupValues[1].toIntOrNull() ?: continue
                if (pct in 5..95) return pct
            }
        }
        return null
    }

    fun extractVoucherCodes(text: String): List<String> {
        val found = mutableListOf<String>()
        val explicit = Regex("(?:mã|ma|code|voucher|nhập|nhap)\\s*[:\\-]?\\s*([A-Z0-9][A-Z0-9_-]{3,20})\\b", RegexOption.IGNORE_CASE)
        for (m in explicit.findAll(text)) {
            val code = m.groupValues[1].uppercase(Locale.ROOT)
            if (code !in NON_VOUCHER_UPPER && code.any { it.isLetter() } && code !in found) {
                found.add(code)
            }
        }
        val tokenPat = Regex("\\b([A-Z]{2,}[0-9]+[A-Z0-9]*|[A-Z0-9]*[0-9]+[A-Z]{2,})\\b")
        for (m in tokenPat.findAll(text)) {
            val tok = m.groupValues[1]
            if (tok !in NON_VOUCHER_UPPER && tok.length in 4..20 && tok !in found) {
                found.add(tok)
            }
        }
        return found
    }

    fun parseGroupAndSender(title: String, subText: String = "", conversationTitle: String = ""): Pair<String, String> {
        val conv = normalizeNfc(conversationTitle)
        val t = normalizeNfc(title)
        val sub = normalizeNfc(subText)
        if (conv.isNotBlank()) return conv to t
        if (sub.isNotBlank()) return sub to t
        if (" @ " in t) {
            val parts = t.split(" @ ", limit = 2)
            return parts[1].trim() to parts[0].trim()
        }
        if (": " in t) {
            val parts = t.split(": ", limit = 2)
            return parts[0].trim() to parts[1].trim()
        }
        return t to ""
    }

    fun parseNaturalPreference(text: String): List<ShoppingPreferenceEntity> {
        if (text.isBlank()) return emptyList()
        val clauses = text.trim().split(Regex("[,;\\n]+|\\s+và\\s+", RegexOption.IGNORE_CASE))
        val now = Instant.now().toString()
        val stopWords = setOf(
            "toi", "muon", "mua", "can", "tim", "duoi", "tren", "tu", "tro", "len",
            "giam", "gia", "sale", "dong", "vnd", "trieu", "nghin", "ngan", "tr", "k",
            "nam", "nu", "cho", "va", "hoac", "voi", "cac", "loai"
        )
        val results = mutableListOf<ShoppingPreferenceEntity>()
        for (raw in clauses) {
            val clause = raw.trim()
            if (clause.length < 3) continue
            val normed = normVi(clause)
            val prices = extractPrices(clause)
            val maxPrice = if (prices.isNotEmpty() && !("tren" in normed && "duoi" !in normed)) prices.maxOrNull() else null
            val minPrice = if (prices.isNotEmpty() && "tren" in normed && "duoi" !in normed) prices.minOrNull() else null
            val minDiscount = extractDiscountPercent(clause)
            val brand = detectBrand(clause) ?: ""
            val platform = detectPlatform(clause) ?: ""
            val cat = when {
                SYNONYM_GROUPS["giay dep"]!!.any { it in normed } -> "Giày dép"
                SYNONYM_GROUPS["dau goi"]!!.any { it in normed } -> "Chăm sóc tóc"
                SYNONYM_GROUPS["quan ao"]!!.any { it in normed } -> "Quần áo"
                else -> "Khác"
            }
            val words = Regex("[a-z0-9]+").findAll(normed).map { it.value }
                .filter { it !in stopWords && it.length >= 2 && it.toLongOrNull() == null }
                .distinct().take(8).toList()
            val cleanTitle = clause
                .replace(Regex("^(Tôi muốn mua|Muốn mua|Cần mua|Tìm)\\s+", RegexOption.IGNORE_CASE), "")
                .replace(Regex("\\b(dưới|duoi|trên|tren|từ|tu|giảm|giam|tối đa|toi da)\\b.*$", RegexOption.IGNORE_CASE), "")
                .trim().ifEmpty { clause }

            results.add(
                ShoppingPreferenceEntity(
                    id = "pref-${UUID.randomUUID().toString().take(10)}",
                    name = cleanTitle.take(80),
                    naturalText = clause,
                    productName = cleanTitle.take(80),
                    category = cat,
                    brand = brand,
                    minPrice = minPrice,
                    maxPrice = maxPrice,
                    minDiscountPercent = minDiscount,
                    platform = platform,
                    requiredKeywordsJson = JSONArray(words).toString(),
                    priorityLevel = if (maxPrice != null || minDiscount != null) "HIGH" else "MEDIUM",
                    createdAt = now,
                    updatedAt = now
                )
            )
        }
        return results
    }

    private fun wordMatch(needle: String, haystack: String): Boolean {
        if (needle.isBlank()) return false
        return Regex("(?<!\\w)${Regex.escape(needle)}(?!\\w)").containsMatchIn(haystack)
    }

    private fun similarity(a: String, b: String): Double {
        if (a == b) return 1.0
        val maxLen = max(a.length, b.length)
        if (maxLen == 0) return 1.0
        val dp = Array(a.length + 1) { IntArray(b.length + 1) }
        for (i in 0..a.length) dp[i][0] = i
        for (j in 0..b.length) dp[0][j] = j
        for (i in 1..a.length) {
            for (j in 1..b.length) {
                val cost = if (a[i - 1] == b[j - 1]) 0 else 1
                dp[i][j] = minOf(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
            }
        }
        return 1.0 - dp[a.length][b.length].toDouble() / maxLen.toDouble()
    }

    private fun fuzzyMatch(needle: String, tokens: List<String>): Boolean {
        if (needle.length < 4) return false
        val parts = needle.split(" ")
        if (parts.size == 1) {
            return tokens.any { it.length >= 4 && similarity(needle, it) >= 0.82 }
        }
        for (i in 0..max(0, tokens.size - parts.size)) {
            val phrase = tokens.subList(i, minOf(tokens.size, i + parts.size)).joinToString(" ")
            if (similarity(needle, phrase) >= 0.84) return true
        }
        return false
    }

    private fun expandSynonyms(kw: String): List<String> {
        val out = mutableListOf(kw)
        for ((key, syns) in SYNONYM_GROUPS) {
            if (kw == key || kw in syns || syns.any { it in kw }) {
                for (s in syns) if (s !in out) out.add(s)
            }
        }
        return out
    }

    private fun parseJsonStringList(jsonStr: String): List<String> {
        return try {
            val arr = JSONArray(jsonStr)
            (0 until arr.length()).map { arr.optString(it) }.filter { it.isNotBlank() }
        } catch (_: Exception) {
            emptyList()
        }
    }

    fun analyzeOffline(
        message: String,
        group: ZaloGroupEntity?,
        preferences: List<ShoppingPreferenceEntity>,
        fallbackKeywords: List<String> = emptyList()
    ): Pair<AnalysisOutput, Boolean> {
        val normed = normVi(message)
        val tokens = Regex("[a-z0-9]+").findAll(normed).map { it.value }.toList()
        val urls = extractUrls(message)
        val prices = extractPrices(message).sorted()
        var discountPct = extractDiscountPercent(message)
        val codes = extractVoucherCodes(message)
        val platform = detectPlatform(message, urls)
        val brand = detectBrand(message)

        val salePrice = prices.firstOrNull()
        val origPrice = if (prices.size >= 2) prices.last() else null
        if (discountPct == null && origPrice != null && salePrice != null && origPrice > salePrice && origPrice > 0) {
            discountPct = ((1.0 - salePrice.toDouble() / origPrice.toDouble()) * 100.0).roundToInt()
        }

        val isVoucherSignal = codes.isNotEmpty() || discountPct != null || urls.isNotEmpty() || VOUCHER_SIGNALS.any { it in normed }

        val groupExcludes = group?.let { parseJsonStringList(it.excludeKeywordsJson).map(::normVi) } ?: emptyList()
        for (ex in groupExcludes) {
            if (wordMatch(ex, normed)) {
                return AnalysisOutput(
                    isRelevant = false,
                    isVoucher = isVoucherSignal,
                    confidence = 0.9,
                    category = "Khác",
                    brand = brand,
                    originalPrice = origPrice,
                    salePrice = salePrice,
                    discountPercent = discountPct,
                    voucherCode = codes.firstOrNull(),
                    platform = platform,
                    productUrl = urls.firstOrNull(),
                    priority = "LOW",
                    reason = "Loại trừ theo từ khóa nhóm: '$ex'."
                ) to false
            }
        }

        var bestScore = 0.0
        var bestReason = ""
        var bestPref: ShoppingPreferenceEntity? = null
        var needsAi = false
        val matchedKws = mutableListOf<String>()

        for (pref in preferences.filter { it.enabled && (group == null || (group.useGlobalPreferences && (parseJsonStringList(it.groupIdsJson).isEmpty() || group.id in parseJsonStringList(it.groupIdsJson)))) }) {
            val prefExcl = parseJsonStringList(pref.excludeKeywordsJson).map(::normVi)
            if (prefExcl.any { wordMatch(it, normed) }) continue

            var pScore = 0.0
            val hits = mutableListOf<String>()
            val terms = parseJsonStringList(pref.requiredKeywordsJson).toMutableList()
            if (pref.brand.isNotBlank()) terms.add(pref.brand)
            if (pref.productName.isNotBlank()) terms.add(pref.productName)

            for (term in terms) {
                val tn = normVi(term)
                if (tn.isBlank()) continue
                if (wordMatch(tn, normed)) {
                    pScore += 0.70
                    hits.add(term)
                } else {
                    val syns = expandSynonyms(tn)
                    val synHit = syns.drop(1).firstOrNull { wordMatch(it, normed) }
                    if (synHit != null) {
                        pScore += 0.65
                        hits.add("$term~$synHit")
                    } else if (fuzzyMatch(tn, tokens)) {
                        pScore += 0.22
                        hits.add("$term?")
                    }
                }
            }
            if (hits.isEmpty()) continue

            var ok = true
            if (pref.brand.isNotBlank() && normVi(pref.brand) !in normed) {
                ok = false
                needsAi = true
            }
            if (pref.platform.isNotBlank() && platform != null && normVi(pref.platform) != normVi(platform)) {
                ok = false
            }
            if (pref.maxPrice != null) {
                if (salePrice != null) {
                    if (salePrice > pref.maxPrice) ok = false else pScore += 0.20
                } else {
                    needsAi = true
                }
            }
            if (pref.minPrice != null && salePrice != null && salePrice < pref.minPrice) ok = false
            if (pref.minDiscountPercent != null) {
                if (discountPct != null) {
                    if (discountPct < pref.minDiscountPercent) ok = false else pScore += 0.15
                } else {
                    needsAi = true
                }
            }
            if (isVoucherSignal) pScore += 0.20

            if (ok && pScore > bestScore) {
                bestScore = minOf(1.0, pScore)
                bestPref = pref
                matchedKws.clear()
                matchedKws.addAll(hits)
                bestReason = "Khớp nhu cầu '${pref.name}' (${hits.take(4).joinToString(", ")})."
            }
        }

        val extraKws = (group?.let { parseJsonStringList(it.priorityKeywordsJson) } ?: emptyList()) + fallbackKeywords
        for (kw in extraKws) {
            val kwn = normVi(kw)
            if (kwn.isNotBlank() && (wordMatch(kwn, normed) || expandSynonyms(kwn).drop(1).any { wordMatch(it, normed) })) {
                if (kw !in matchedKws) matchedKws.add(kw)
                bestScore = maxOf(bestScore, 0.70)
                if (bestReason.isBlank()) bestReason = "Khớp từ khóa theo dõi: '$kw'."
            }
        }

        if (group != null && !group.useGlobalPreferences && group.customNeeds.isNotBlank()) {
            val nTokens = group.customNeeds.split(',', ';', '\n').map(::normVi).filter { it.isNotBlank() }
            val hits = nTokens.filter { wordMatch(it, normed) || fuzzyMatch(it, tokens) }
            if (hits.isNotEmpty()) {
                bestScore = maxOf(bestScore, minOf(0.85, 0.65 + 0.15 * hits.size + if (isVoucherSignal) 0.2 else 0.0))
                if (bestReason.isBlank()) bestReason = "Khớp nhu cầu riêng của nhóm '${group.displayName}'."
            }
        }

        if (group != null && ((group.maxPrice != null && salePrice != null && salePrice > group.maxPrice) || (group.minDiscountPercent != null && discountPct != null && discountPct < group.minDiscountPercent))) {
            bestScore = 0.0
            needsAi = false
        }
        val isRelevant = bestScore >= 0.45 && (isVoucherSignal || bestScore >= 0.65)
        if (!isRelevant && isVoucherSignal && (matchedKws.isNotEmpty() || message.length >= 20)) {
            needsAi = true
        }

        val category = bestPref?.category?.takeIf { it.isNotBlank() && it != "Khác" } ?: when {
            SYNONYM_GROUPS["giay dep"]!!.any { wordMatch(it, normed) } -> "Giày dép"
            SYNONYM_GROUPS["dau goi"]!!.any { wordMatch(it, normed) } -> "Chăm sóc tóc"
            SYNONYM_GROUPS["quan ao"]!!.any { wordMatch(it, normed) } -> "Quần áo"
            else -> "Khác"
        }
        val firstLine = message.lineSequence().map { it.trim() }.firstOrNull { it.isNotBlank() } ?: message.trim()
        val productName = bestPref?.productName?.takeIf { it.isNotBlank() } ?: firstLine.take(90)
        val priority = when {
            bestScore >= 0.78 -> "HIGH"
            bestScore >= 0.50 -> "MEDIUM"
            else -> "LOW"
        }

        val output = AnalysisOutput(
            isRelevant = isRelevant,
            isVoucher = isVoucherSignal,
            confidence = minOf(0.95, maxOf(0.15, bestScore)),
            productName = if (isRelevant || isVoucherSignal) productName else null,
            category = category,
            brand = brand,
            originalPrice = origPrice,
            salePrice = salePrice,
            discountPercent = discountPct,
            voucherCode = codes.firstOrNull(),
            platform = platform,
            productUrl = urls.firstOrNull(),
            priority = priority,
            reason = bestReason.ifBlank {
                if (isVoucherSignal) "Có tín hiệu giảm giá nhưng chưa khớp đủ điều kiện."
                else "Không liên quan đến nhu cầu mua sắm."
            },
            analysisMethod = "OFFLINE",
            score = bestScore
        )
        val shouldConsultAi = !isRelevant && needsAi && bestScore > 0
        return output to shouldConsultAi
    }
}
