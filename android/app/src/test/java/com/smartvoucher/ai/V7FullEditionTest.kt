package com.smartvoucher.ai

import com.smartvoucher.ai.data.local.*
import com.smartvoucher.ai.domain.V7Engines
import org.junit.Assert.*
import org.junit.Test
import java.security.MessageDigest

/** Unit test kiểm tra các mô-đun V7.0 Full Edition trên Android (Price Tracker, Wishlist, Security Scanner, AI Learning, Assistant Offline, SemVer SHA-256, Migration SQL). */
class V7FullEditionTest {

    @Test
    fun testCanonicalizationVariantAndPriceSummary() {
        val (k1, d1) = V7Engines.canonicalizeProductName("Flash sale Dầu gội Clear Men 630g chỉ còn 119k mã CLR119", "Clear")
        val (k2, _) = V7Engines.canonicalizeProductName("Dầu gội Clear Men 630g giảm 40% còn 125k", "Clear")
        val (k3, _) = V7Engines.canonicalizeProductName("Ưu đãi giá sốc Dầu gội Clear Men 630g 119.000đ", "Clear")
        assertEquals(k1, k2)
        assertEquals(k1, k3)
        assertTrue(d1.contains("Clear", ignoreCase = true))
        assertEquals("630g", V7Engines.extractVariant("Dầu gội Clear Men 630g"))

        val points = listOf(
            PriceHistoryEntity(
                id = "p1", canonicalKey = k1, productName = "Clear Men 630g", brand = "Clear",
                category = "Chăm sóc tóc", platform = "Shopee", variant = "630g",
                originalPrice = null, salePrice = 149_000L, discountPercent = null,
                voucherCode = null, sourceVoucherId = null, recordedAt = "2026-12-01T10:00:00Z"
            ),
            PriceHistoryEntity(
                id = "p2", canonicalKey = k1, productName = "Clear Men 630g", brand = "Clear",
                category = "Chăm sóc tóc", platform = "Lazada", variant = "630g",
                originalPrice = null, salePrice = 119_000L, discountPercent = null,
                voucherCode = null, sourceVoucherId = null, recordedAt = "2026-12-10T10:00:00Z"
            )
        )
        val summary = V7Engines.summarizePriceGroups(points).first()
        assertEquals(119_000L, summary.minPrice)
        assertEquals(149_000L, summary.maxPrice)
        assertEquals(134_000L, summary.avgPrice)
        assertTrue(summary.isRecordLow)
        assertEquals("Lazada", summary.platformSummaries.first().platform)
    }

    @Test
    fun testWishlistMatchingAndTargetAlert() {
        val (key, _) = V7Engines.canonicalizeProductName("Giày Adidas Runfalcon", "Adidas")
        val wish = WishlistItemEntity(
            id = "w1",
            productName = "Giày Adidas Runfalcon",
            canonicalKey = key,
            brand = "Adidas",
            category = "Giày dép",
            targetPrice = 700_000L,
            maxPrice = 950_000L,
            preferredPlatform = null,
            notes = "",
            createdAt = "2026-12-01T00:00:00Z",
            updatedAt = "2026-12-01T00:00:00Z"
        )
        val voucher = VoucherEntity(
            id = "v1", productName = "Giày Adidas Runfalcon", category = "Giày dép", brand = "Adidas",
            originalPrice = 1_400_000L, salePrice = 649_000L, discountPercent = 54,
            voucherCode = "RUN54", platform = "Shopee", productUrl = "https://shopee.vn/run",
            receivedAt = "2026-12-11T09:00:00Z", expiryDate = null, sourceGroupId = "g1",
            sourceGroupName = "Săn Sale", matchScore = 0.9, analysisMethod = "OFFLINE",
            confidence = 0.9, reason = "Match", rawMessage = "Runfalcon 649k", contentHash = "h1",
            updatedAt = "2026-12-11T09:00:00Z"
        )
        val hit = V7Engines.matchWishlistItem(wish, voucher, avgHistoryPrice = 850_000L, minHistoryPrice = 720_000L, dropAlertPercent = 10)
        assertNotNull(hit)
        assertTrue(hit!!.isRecordLow)
        assertTrue(hit.reason.contains("mục tiêu"))
    }

    @Test
    fun testSecurityScannerMatrixBlocksSuspiciousUrls() {
        val safe = V7Engines.scanUrl("https://shopee.vn/flash-sale")
        assertEquals("SAFE", safe.riskLevel)
        assertFalse(safe.blockedAutoOpen)

        val suspicious = listOf(
            "http://shopee.vn/item",
            "https://bit.ly/dealhot",
            "hxxp://sh0pee.vn/login",
            "http://10.0.0.5/auth",
            "https://xn--shope-esa.vn/claim",
            "https://sh0pee.vn/gift",
            "https://nhanqua.tk/verify-bank?otp=123"
        )
        for (url in suspicious) {
            val rep = V7Engines.scanUrl(url)
            assertTrue("Phải chặn auto-open cho: $url", rep.blockedAutoOpen)
            assertNotEquals("SAFE", rep.riskLevel)
        }
    }

    @Test
    fun testAiLearningRecommendationAndOfflineToggle() {
        val v1 = VoucherEntity(
            id = "v1", productName = "Giày Adidas Duramo", category = "Giày dép", brand = "Adidas",
            originalPrice = 1_500_000L, salePrice = 750_000L, discountPercent = 50,
            voucherCode = "ADI50", platform = "Shopee", productUrl = null,
            receivedAt = "2026-12-11T09:00:00Z", expiryDate = null, sourceGroupId = "g1",
            sourceGroupName = "Sale", matchScore = 0.70, analysisMethod = "OFFLINE",
            confidence = 0.8, reason = "OK", rawMessage = "Duramo", contentHash = "c1",
            updatedAt = "2026-12-11T09:00:00Z"
        )
        val v2 = v1.copy(id = "v2", productName = "Áo thun Basic", category = "Quần áo", brand = "Routine", matchScore = 0.82, contentHash = "c2")
        val events = listOf(
            AiLearningEventEntity(
                id = "e1", voucherId = "v1", canonicalKey = "adidas-duramo",
                category = "Giày dép", brand = "Adidas", platform = "Shopee", salePrice = 750_000L,
                action = "PURCHASED", weightDelta = 2.0, createdAt = "2026-12-10T00:00:00Z"
            ),
            AiLearningEventEntity(
                id = "e2", voucherId = "v2",
                canonicalKey = V7Engines.canonicalizeProductName(v2.productName, v2.brand).first,
                category = "Quần áo", brand = "Routine", platform = "Lazada", salePrice = 199_000L,
                action = "NOT_INTERESTED", weightDelta = -2.0, createdAt = "2026-12-10T00:00:00Z"
            )
        )
        val recsOn = V7Engines.recommendVouchers(listOf(v1, v2), events, AppSettingsState(aiLearningEnabled = true))
        assertEquals("v1", recsOn.first().voucher.id)
        assertTrue(recsOn.first().reasons.any { "Adidas" in it })

        val recsOff = V7Engines.recommendVouchers(listOf(v1, v2), events, AppSettingsState(aiLearningEnabled = false))
        assertEquals("v2", recsOff.first().voucher.id)
    }

    @Test
    fun testShoppingAssistantOfflineGroundedAnswer() {
        val v = VoucherEntity(
            id = "v1", productName = "Giày Nike Pegasus", category = "Giày dép", brand = "Nike",
            originalPrice = 2_400_000L, salePrice = 1_190_000L, discountPercent = 50,
            voucherCode = "NIKE119", platform = "Shopee", productUrl = null,
            receivedAt = "2026-12-11T09:00:00Z", expiryDate = null, sourceGroupId = "g1",
            sourceGroupName = "Sale", matchScore = 0.9, analysisMethod = "OFFLINE",
            confidence = 0.9, reason = "OK", rawMessage = "Nike", contentHash = "c1",
            updatedAt = "2026-12-11T09:00:00Z"
        )
        val answer = V7Engines.answerShoppingAssistantOffline("giày Nike", listOf(v), emptyList(), emptyList(), emptyList())
        assertTrue("NIKE119" in answer)
        assertTrue("Shopee" in answer)
    }

    @Test
    fun testSemVerGitHubReleaseParsingAndSha256Verification() {
        assertTrue(V7Engines.compareSemVer("7.0.1", "7.0.0") > 0)
        assertEquals(0, V7Engines.compareSemVer("v7.0.0", "7.0.0"))

        val payloadBytes = "SmartVoucherAI-V7.0.1.apk".toByteArray()
        val digestHex = MessageDigest.getInstance("SHA-256").digest(payloadBytes).joinToString("") { "%02x".format(it) }
        val json = """
            {
              "tag_name": "v7.0.1",
              "name": "Smart Voucher AI V7.0.1",
              "html_url": "https://github.com/VanBinh2/Doc-chat-zalo/releases/tag/v7.0.1",
              "body": "Fix bug\n$digestHex  SmartVoucherAI_V7.0.1_Android.apk",
              "published_at": "2026-12-12T00:00:00Z",
              "assets": [
                {
                  "name": "SmartVoucherAI_V7.0.1_Android.apk",
                  "browser_download_url": "https://github.com/VanBinh2/Doc-chat-zalo/releases/download/v7.0.1/SmartVoucherAI_V7.0.1_Android.apk",
                  "digest": "sha256:$digestHex"
                }
              ]
            }
        """.trimIndent()
        val info = V7Engines.parseGitHubRelease(json, "7.0.0")
        assertTrue(info.hasUpdate)
        assertEquals("7.0.1", info.latestVersion)
        assertEquals(digestHex, info.expectedSha256)
        assertTrue(V7Engines.verifySha256(payloadBytes, digestHex))
        assertFalse(V7Engines.verifySha256("tampered".toByteArray(), digestHex))
    }
}
