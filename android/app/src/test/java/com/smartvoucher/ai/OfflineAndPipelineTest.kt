package com.smartvoucher.ai

import com.smartvoucher.ai.data.local.ZaloGroupEntity
import com.smartvoucher.ai.domain.TextAndFilterEngine
import org.junit.Assert.*
import org.junit.Test

/** Unit test kiểm tra chuẩn hóa tiếng Việt, trích xuất giá/mã/% và bộ lọc Offline trên Android. */
class OfflineAndPipelineTest {

    @Test
    fun testNaturalPreferenceParsingAndExtraction() {
        val prefs = TextAndFilterEngine.parseNaturalPreference(
            "Tôi muốn mua giày sneaker nam dưới 1 triệu đồng, dầu gội Clear dưới 150 nghìn đồng"
        )
        assertEquals(2, prefs.size)
        assertEquals(1_000_000L, prefs[0].maxPrice)
        assertEquals("Giày dép", prefs[0].category)
        assertEquals(150_000L, prefs[1].maxPrice)
        assertEquals("Clear", prefs[1].brand)
    }

    @Test
    fun testVietnameseNoDiacriticsAndOfflineMatch() {
        val prefs = TextAndFilterEngine.parseNaturalPreference("giày sneaker nam dưới 1 triệu")
        val group = ZaloGroupEntity(
            id = "g1",
            zaloName = "Săn Sale",
            displayName = "Săn Sale",
            excludeKeywordsJson = "[\"fake\"]",
            createdAt = "2026-12-11T00:00:00Z",
            updatedAt = "2026-12-11T00:00:00Z"
        )
        val (out, _) = TextAndFilterEngine.analyzeOffline(
            "Flash sale giay the thao Adidas chi con 699k giam 42% ma SHOE50 https://shopee.vn/item",
            group,
            prefs
        )
        assertTrue(out.isRelevant)
        assertEquals(699_000L, out.salePrice)
        assertEquals(42, out.discountPercent)
        assertEquals("SHOE50", out.voucherCode)
        assertEquals("Shopee", out.platform)
    }

    @Test
    fun testExcludeKeywordAndPiiRedaction() {
        val prefs = TextAndFilterEngine.parseNaturalPreference("giày sneaker dưới 1 triệu")
        val group = ZaloGroupEntity(
            id = "g1",
            zaloName = "Săn Sale",
            displayName = "Săn Sale",
            excludeKeywordsJson = "[\"rep 1:1\"]",
            createdAt = "2026-12-11T00:00:00Z",
            updatedAt = "2026-12-11T00:00:00Z"
        )
        val (out, _) = TextAndFilterEngine.analyzeOffline("Giày sneaker rep 1:1 500k mã FAKE50", group, prefs)
        assertFalse(out.isRelevant)

        val redacted = TextAndFilterEngine.redactPii("SĐT 0987654321 email abc@test.com mã SALE30")
        assertFalse("0987654321" in redacted)
        assertFalse("abc@test.com" in redacted)
        assertTrue("SALE30" in redacted)
    }

    @Test
    fun testVoucherCodeEndingWithKDoesNotPollutePrices() {
        val msg = "Giày sneaker Nike giảm 40% còn 850k mã NIKE45K"
        assertEquals(listOf(850_000L), TextAndFilterEngine.extractPrices(msg))
        assertTrue("NIKE45K" in TextAndFilterEngine.extractVoucherCodes(msg))
    }

    @Test
    fun testFirebaseSnippetParserAndSecretSanitization() {
        val js = """
            const firebaseConfig = {
              apiKey: "AIzaSyFakeWebKeyExample1234567890abcd",
              authDomain: "smart-voucher-v61.firebaseapp.com",
              projectId: "smart-voucher-v61",
              appId: "1:123456789:web:abcdef"
            };
        """.trimIndent()
        val parsed = TextAndFilterEngine.parseFirebaseConfigSnippet(js)
        assertNotNull(parsed)
        assertEquals("smart-voucher-v61", parsed!!.projectId)
        assertEquals("AIzaSyFakeWebKeyExample1234567890abcd", parsed.webApiKey)
        assertEquals("1:123456789:web:abcdef", parsed.appId)

        val cleaned = TextAndFilterEngine.sanitizeSecrets(
            "Error key=AIzaSyFakeWebKeyExample1234567890abcd email test@example.com",
            listOf("AIzaSyFakeWebKeyExample1234567890abcd")
        )
        assertFalse("AIzaSyFakeWebKey" in cleaned)
        assertFalse("test@example.com" in cleaned)
    }

    @Test
    fun testOperatingModes() {
        assertEquals("OFFLINE", TextAndFilterEngine.computeOperatingMode(false, false, false, false))
        assertEquals("GEMINI", TextAndFilterEngine.computeOperatingMode(true, true, false, false))
        assertEquals("FIREBASE", TextAndFilterEngine.computeOperatingMode(false, false, true, true))
        assertEquals("FULL", TextAndFilterEngine.computeOperatingMode(true, true, true, true))
    }
}
