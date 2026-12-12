package com.smartvoucher.ai.data.repository

import android.content.Context
import android.net.Uri
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.smartvoucher.ai.data.local.*
import com.smartvoucher.ai.data.remote.FirebaseSyncClient
import com.smartvoucher.ai.data.remote.GeminiClient
import com.smartvoucher.ai.domain.*
import com.smartvoucher.ai.service.ReminderWorker
import com.smartvoucher.ai.service.SyncWorker
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.time.temporal.ChronoUnit
import java.util.Locale
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Kho dữ liệu trung tâm điều phối Room Database, Bộ lọc Offline, Gemini AI, Đồng bộ Firebase và các module V7.0. */
class VoucherRepository(
    private val context: Context,
    val db: AppDatabase,
    val storage: SecureStorage,
    val gemini: GeminiClient,
    val firebase: FirebaseSyncClient
) {
    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .build()

    suspend fun initMigrationAndCleanup() {
        storage.migrateFromV5IfNeeded(db)
        storage.ensureDeviceId()
        val cutoff = Instant.now().minus(90, ChronoUnit.DAYS).toString()
        db.notificationDao().deleteOlderThan(cutoff)
        restorePendingReminders()
    }

    suspend fun restorePendingReminders() {
        val pending = db.reminderDao().getPending()
        for (r in pending) {
            ReminderWorker.schedule(context, r)
        }
    }

    suspend fun processIncomingMessage(
        sourceApp: String,
        title: String,
        content: String,
        expandedContent: String = "",
        subText: String = "",
        conversationTitle: String = "",
        notificationKey: String = "",
        bypassGroupCheck: Boolean = false
    ): Triple<String, VoucherEntity?, AnalysisOutput?> {
        val settings = storage.getSettings()
        if (!settings.appEnabled) return Triple("IGNORED_DISABLED", null, null)

        val (groupNameRaw, senderName) = TextAndFilterEngine.parseGroupAndSender(title, subText, conversationTitle)
        val bodyRaw = expandedContent.ifBlank { content }.trim()
        val normalizedBody = TextAndFilterEngine.normalizeNfc(bodyRaw)
        if (normalizedBody.isBlank()) return Triple("IGNORED_EMPTY", null, null)

        val hash = TextAndFilterEngine.sha256("${TextAndFilterEngine.normVi(groupNameRaw)}\n${TextAndFilterEngine.normVi(normalizedBody)}")
        val now = Instant.now().toString()

        val matchedGroup = if (bypassGroupCheck) null else findTrackedGroup(groupNameRaw, title)
        if (!bypassGroupCheck && matchedGroup == null) {
            if (groupNameRaw.isNotBlank()) {
                val existing = db.discoveredGroupDao().find(groupNameRaw)
                db.discoveredGroupDao().upsert(
                    DiscoveredGroupEntity(
                        zaloName = groupNameRaw,
                        sampleTitle = title.take(140),
                        seenCount = (existing?.seenCount ?: 0) + 1,
                        lastSeenAt = now
                    )
                )
            }
            db.notificationDao().insert(
                NotificationLogEntity(
                    id = "ntf-${UUID.randomUUID().toString().take(10)}",
                    sourceApp = sourceApp,
                    notificationKey = notificationKey,
                    groupNameRaw = groupNameRaw,
                    senderName = senderName,
                    title = title,
                    content = content,
                    expandedContent = expandedContent,
                    contentHash = hash,
                    status = "IGNORED_UNTRACKED",
                    matchedGroupId = null,
                    voucherId = null,
                    receivedAt = now
                )
            )
            return Triple("IGNORED_UNTRACKED", null, null)
        }

        val dedupCutoff = Instant.now().minus(1, ChronoUnit.HOURS).toString()
        if (!bypassGroupCheck && db.notificationDao().existsSince(hash, dedupCutoff)) {
            return Triple("IGNORED_DUPLICATE", null, null)
        }

        val allPrefs = db.preferenceDao().getEnabled()
        val fallbackKws = settings.fallbackKeywords.split(",").map { it.trim() }.filter { it.isNotBlank() }
        val (offlineRes, shouldConsultAi) = TextAndFilterEngine.analyzeOffline(normalizedBody, matchedGroup, allPrefs, fallbackKws)

        val finalRes = if (shouldConsultAi && settings.aiEnabled) {
            val needsSummary = buildNeedsSummary(matchedGroup, allPrefs)
            gemini.analyzeMessage(normalizedBody, needsSummary, offlineRes)
        } else {
            offlineRes
        }

        if (!finalRes.isRelevant) {
            db.notificationDao().insert(
                NotificationLogEntity(
                    id = "ntf-${UUID.randomUUID().toString().take(10)}",
                    sourceApp = sourceApp,
                    notificationKey = notificationKey,
                    groupNameRaw = groupNameRaw,
                    senderName = senderName,
                    title = title,
                    content = content,
                    expandedContent = expandedContent,
                    contentHash = hash,
                    status = "IGNORED_NO_MATCH",
                    matchedGroupId = matchedGroup?.id,
                    voucherId = null,
                    receivedAt = now
                )
            )
            return Triple("IGNORED_NO_MATCH", null, finalRes)
        }

        val existingVoucher = db.voucherDao().findByHash(hash)
        val voucherId = existingVoucher?.id ?: "vch-${UUID.randomUUID().toString().take(10)}"
        val voucher = VoucherEntity(
            id = voucherId,
            productName = finalRes.productName ?: normalizedBody.take(80),
            category = finalRes.category,
            brand = finalRes.brand,
            originalPrice = finalRes.originalPrice,
            salePrice = finalRes.salePrice,
            discountPercent = finalRes.discountPercent,
            voucherCode = finalRes.voucherCode,
            platform = finalRes.platform,
            productUrl = finalRes.productUrl,
            receivedAt = existingVoucher?.receivedAt ?: now,
            expiryDate = finalRes.expiryDate,
            sourceGroupId = matchedGroup?.id ?: "ocr-manual",
            sourceGroupName = matchedGroup?.displayName ?: groupNameRaw.ifBlank { "OCR Thủ công" },
            matchScore = finalRes.score,
            analysisMethod = finalRes.analysisMethod,
            confidence = finalRes.confidence,
            reason = finalRes.reason,
            rawMessage = normalizedBody,
            contentHash = hash,
            updatedAt = now
        )
        db.voucherDao().upsert(voucher)

        // V7.0: Quét bảo mật liên kết URL nếu có
        voucher.productUrl?.takeIf { it.isNotBlank() }?.let { url ->
            val report = V7Engines.scanUrl(url)
            db.securityScanDao().insert(
                SecurityScanEntity(
                    id = "sec-${UUID.randomUUID().toString().take(10)}",
                    targetUrl = report.targetUrl,
                    domain = report.domain,
                    riskLevel = report.riskLevel,
                    flagsJson = JSONArray(report.flags).toString(),
                    recommendations = report.recommendations,
                    blockedAutoOpen = settings.securityBlockSuspiciousLinks && report.blockedAutoOpen,
                    scannedAt = now
                )
            )
        }

        // V7.0: Ghi lịch sử giá & đối chiếu Wishlist
        if (voucher.salePrice != null && voucher.salePrice > 0) {
            val (cKey, display) = V7Engines.canonicalizeProductName(voucher.productName, voucher.brand)
            val variant = V7Engines.extractVariant(normalizedBody)
            val historyEntry = PriceHistoryEntity(
                id = "ph-${UUID.randomUUID().toString().take(10)}",
                canonicalKey = cKey,
                productName = display,
                brand = voucher.brand,
                variant = variant,
                category = voucher.category,
                platform = voucher.platform,
                originalPrice = voucher.originalPrice,
                salePrice = voucher.salePrice,
                discountPercent = voucher.discountPercent,
                voucherCode = voucher.voucherCode,
                sourceVoucherId = voucher.id,
                recordedAt = now
            )
            db.priceHistoryDao().upsert(historyEntry)

            val prevList = db.priceHistoryDao().listByCanonicalKey(cKey).filter { it.id != historyEntry.id }
            val avgPrev = prevList.takeIf { it.isNotEmpty() }?.map { it.salePrice }?.average()?.toLong()
            val minPrev = prevList.minOfOrNull { it.salePrice }
            for (wish in db.wishlistDao().getAll()) {
                val outcome = V7Engines.matchWishlistItem(wish, voucher, avgPrev, minPrev, settings.priceDropAlertPercent)
                if (outcome != null) {
                    db.wishlistDao().upsert(
                        wish.copy(
                            lastMatchedPrice = voucher.salePrice,
                            lastMatchedAt = now,
                            updatedAt = now
                        )
                    )
                    db.logDao().insert(
                        AppLogEntity(
                            level = "INFO",
                            component = "Wishlist",
                            message = "Khớp '${wish.productName}': ${voucher.salePrice}đ (${outcome.reason})",
                            createdAt = now
                        )
                    )
                }
            }
        }

        db.notificationDao().insert(
            NotificationLogEntity(
                id = "ntf-${UUID.randomUUID().toString().take(10)}",
                sourceApp = sourceApp,
                notificationKey = notificationKey,
                groupNameRaw = groupNameRaw,
                senderName = senderName,
                title = title,
                content = content,
                expandedContent = expandedContent,
                contentHash = hash,
                status = "PROCESSED",
                matchedGroupId = matchedGroup?.id,
                voucherId = voucher.id,
                receivedAt = now
            )
        )

        if (settings.firebaseEnabled && settings.firebaseAutoSync) {
            enqueueVoucherSync(voucher)
        }

        return Triple("PROCESSED", voucher, finalRes)
    }

    private suspend fun findTrackedGroup(candidate: String, rawTitle: String): ZaloGroupEntity? {
        val c1 = TextAndFilterEngine.normVi(candidate)
        val c2 = TextAndFilterEngine.normVi(rawTitle)
        val groups = db.groupDao().getEnabled()
        groups.firstOrNull {
            val gn = TextAndFilterEngine.normVi(it.zaloName)
            gn.isNotBlank() && (gn == c1 || gn == c2)
        }?.let { return it }

        return groups.firstOrNull {
            val gn = TextAndFilterEngine.normVi(it.zaloName)
            gn.length >= 3 && (gn in c1 || gn in c2)
        }
    }

    private fun buildNeedsSummary(group: ZaloGroupEntity?, prefs: List<ShoppingPreferenceEntity>): String {
        if (group != null && !group.useGlobalPreferences && group.customNeeds.isNotBlank()) {
            return "Nhu cầu riêng nhóm '${group.displayName}': ${group.customNeeds}"
        }
        return prefs.joinToString("\n") { p ->
            val desc = p.naturalText.ifBlank { p.productName.ifBlank { p.name } }
            "- $desc"
        }.ifBlank { "Giày dép, sneaker, dầu gội, chăm sóc tóc, quần áo, áo thun, áo khoác, quần jean" }
    }

    private suspend fun enqueueDeleteTombstone(entityType: String, entityId: String) {
        val now = Instant.now().toString()
        val tombId = "${entityType}__${entityId}"
        db.tombstoneDao().upsert(TombstoneEntity(tombId, entityType, entityId, now))
        val settings = storage.getSettings()
        if (settings.firebaseEnabled && settings.firebaseAutoSync) {
            val payload = JSONObject()
                .put("entity_type", entityType)
                .put("entity_id", entityId)
                .put("deleted_at", now)
                .put("deleted", true)
            db.syncQueueDao().enqueue(
                SyncQueueEntity(
                    id = "tombstones:$tombId",
                    entityType = "tombstones",
                    entityId = tombId,
                    operation = "UPSERT",
                    payloadJson = payload.toString(),
                    createdAt = now,
                    updatedAt = now
                )
            )
            db.syncQueueDao().enqueue(
                SyncQueueEntity(
                    id = "del:$entityType:$entityId",
                    entityType = entityType,
                    entityId = entityId,
                    operation = "DELETE",
                    payloadJson = "{}",
                    createdAt = now,
                    updatedAt = now
                )
            )
            scheduleBackgroundSync()
        }
    }

    suspend fun deleteGroupWithSync(id: String) {
        db.groupDao().deleteById(id)
        enqueueDeleteTombstone("groups", id)
    }

    suspend fun deletePreferenceWithSync(id: String) {
        db.preferenceDao().deleteById(id)
        enqueueDeleteTombstone("preferences", id)
    }

    suspend fun deleteVoucherWithSync(voucher: VoucherEntity) {
        db.voucherDao().deleteById(voucher.id)
        val docKey = voucher.contentHash.ifBlank { voucher.id }
        enqueueDeleteTombstone("vouchers", docKey)
    }

    suspend fun toggleFavoriteWithSync(voucher: VoucherEntity): Boolean {
        val now = Instant.now().toString()
        val isFav = db.voucherDao().isFavorite(voucher.id)
        val docKey = voucher.contentHash.ifBlank { voucher.id }
        return if (isFav) {
            db.voucherDao().removeFavorite(voucher.id)
            enqueueDeleteTombstone("favorites", docKey)
            false
        } else {
            db.tombstoneDao().remove("favorites", docKey)
            db.voucherDao().addFavorite(FavoriteEntity(voucher.id, now))
            recordAiFeedback(voucher, "FAVORITE")
            true
        }
    }

    suspend fun deleteWishlistWithSync(id: String) {
        db.wishlistDao().deleteById(id)
        enqueueDeleteTombstone("wishlist", id)
    }

    suspend fun deleteReminderWithSync(id: String) {
        ReminderWorker.cancel(context, id)
        db.reminderDao().deleteById(id)
        enqueueDeleteTombstone("reminders", id)
    }

    suspend fun deleteBudgetWithSync(id: String) {
        db.budgetDao().deleteById(id)
        enqueueDeleteTombstone("budgets", id)
    }

    suspend fun recordAiFeedback(voucher: VoucherEntity, action: String) {
        val now = Instant.now().toString()
        val cKey = V7Engines.canonicalizeProductName(voucher.productName, voucher.brand).first
        val delta = when (action) {
            "PURCHASED" -> 2.0
            "FAVORITE" -> 1.4
            "NOT_INTERESTED" -> -2.0
            else -> -0.6
        }
        db.aiLearningDao().insert(
            AiLearningEventEntity(
                id = "ail-${UUID.randomUUID().toString().take(10)}",
                voucherId = voucher.id,
                canonicalKey = cKey,
                category = voucher.category,
                brand = voucher.brand,
                platform = voucher.platform,
                salePrice = voucher.salePrice,
                action = action,
                weightDelta = delta,
                createdAt = now
            )
        )
        if (action == "PURCHASED" && voucher.salePrice != null && voucher.salePrice > 0) {
            val month = LocalDate.now().toString().take(7)
            val existing = db.budgetDao().find(voucher.category, month)
                ?: db.budgetDao().find("Tổng hợp", month)
            if (existing != null) {
                db.budgetDao().upsert(
                    existing.copy(
                        spentEstimate = existing.spentEstimate + voucher.salePrice,
                        updatedAt = now
                    )
                )
            }
        }
    }

    suspend fun createReminder(
        title: String,
        message: String,
        leadMinutes: Int,
        voucherId: String? = null
    ): ReminderEntity {
        val now = Instant.now()
        val triggerAt = now.plus(leadMinutes.coerceIn(1, 1440).toLong(), ChronoUnit.MINUTES).toString()
        val id = "rem-${UUID.randomUUID().toString().take(10)}"
        val r = ReminderEntity(
            id = id,
            voucherId = voucherId,
            title = title.trim().ifBlank { "Nhắc nhở Flash Sale" },
            message = message.trim(),
            triggerAt = triggerAt,
            leadMinutes = leadMinutes,
            repeatRule = "ONCE",
            status = "PENDING",
            notificationKey = "remkey-${voucherId ?: id}-${leadMinutes}",
            createdAt = now.toString(),
            updatedAt = now.toString()
        )
        db.reminderDao().upsert(r)
        ReminderWorker.schedule(context, r)
        return r
    }

    suspend fun cancelReminder(id: String) {
        ReminderWorker.cancel(context, id)
        db.reminderDao().updateStatus(id, "CANCELLED", null, Instant.now().toString())
    }

    suspend fun askShoppingAssistant(question: String): Pair<String, String> {
        val vouchers = db.voucherDao().getRecent(100)
        val wishlist = db.wishlistDao().getAll()
        val budgets = db.budgetDao().getAll()
        val prices = db.priceHistoryDao().getRecent(100)
        val offlineAns = V7Engines.answerShoppingAssistantOffline(question, vouchers, wishlist, budgets, prices)
        val contextSummary = buildString {
            appendLine("=== VOUCHER (${vouchers.size}) ===")
            vouchers.take(25).forEach {
                appendLine("- ${it.productName} | Giá: ${it.salePrice ?: 0}đ | Giảm: ${it.discountPercent ?: 0}% | Sàn: ${it.platform ?: "?"} | Mã: ${it.voucherCode ?: "Không"} | Nhóm: ${it.sourceGroupName}")
            }
            appendLine("=== WISHLIST (${wishlist.size}) ===")
            wishlist.take(15).forEach {
                appendLine("- ${it.productName} | Target: ${it.targetPrice ?: 0}đ | Max: ${it.maxPrice ?: 0}đ | Sàn: ${it.preferredPlatform ?: "Bất kỳ"}")
            }
            appendLine("=== BUDGETS (${budgets.size}) ===")
            budgets.forEach {
                appendLine("- ${it.category} (${it.periodMonth}): đã chi ${it.spentEstimate}đ / hạn mức ${it.monthlyLimit}đ")
            }
        }
        return gemini.askGroundedAssistant(question, contextSummary, offlineAns)
    }

    suspend fun checkGitHubUpdate(currentVersion: String = "7.0.1"): Result<UpdateReleaseInfo> = withContext(Dispatchers.IO) {
        runCatching {
            val s = storage.getSettings()
            val repo = s.githubRepo.trim().ifBlank { "VanBinh2/Doc-chat-zalo" }
            val url = "https://api.github.com/repos/$repo/releases/latest"
            val req = Request.Builder()
                .url(url)
                .addHeader("Accept", "application/vnd.github+json")
                .addHeader("User-Agent", "SmartVoucherAI-Android/7.0")
                .get()
                .build()
            httpClient.newCall(req).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    if (resp.code == 404) {
                        return@runCatching UpdateReleaseInfo(
                            currentVersion = currentVersion,
                            latestVersion = currentVersion,
                            hasUpdate = false,
                            releaseName = "Chưa có GitHub Release chính thức",
                            releaseUrl = "https://github.com/$repo/releases",
                            publishedAt = "",
                            changelog = "Kho '$repo' hiện chưa phát hành Release nào.",
                            apkAssetUrl = null,
                            apkAssetName = null,
                            expectedSha256 = null
                        )
                    }
                    throw IllegalStateException("GitHub API HTTP ${resp.code}")
                }
                var info = V7Engines.parseGitHubRelease(raw, currentVersion)
                val apkName = info.apkAssetName
                if (info.expectedSha256 == null && apkName != null) {
                    val assets = JSONObject(raw).optJSONArray("assets")
                    var sumsUrl: String? = null
                    if (assets != null) {
                        for (i in 0 until assets.length()) {
                            val a = assets.getJSONObject(i)
                            val aName = a.optString("name")
                            if (aName.contains("sha256", ignoreCase = true) && aName.endsWith(".txt", ignoreCase = true)) {
                                sumsUrl = a.optString("browser_download_url").takeIf { it.isNotBlank() }
                                break
                            }
                        }
                    }
                    if (sumsUrl != null) {
                        runCatching {
                            val sumsReq = Request.Builder().url(sumsUrl).addHeader("User-Agent", "SmartVoucherAI-Android/7.0").get().build()
                            httpClient.newCall(sumsReq).execute().use { sResp ->
                                if (sResp.isSuccessful) {
                                    val sumsText = sResp.body?.string().orEmpty()
                                    val m = Regex("([0-9a-fA-F]{64})\\s+\\*?${Regex.escape(apkName)}").find(sumsText)
                                    if (m != null) {
                                        info = info.copy(expectedSha256 = m.groupValues[1].lowercase(Locale.ROOT))
                                    }
                                }
                            }
                        }
                    }
                }
                storage.updateSettings {
                    it.copy(
                        lastUpdateCheckAt = Instant.now().toString(),
                        latestKnownVersion = info.latestVersion
                    )
                }
                info
            }
        }
    }

    suspend fun downloadAndVerifyApk(info: UpdateReleaseInfo): Result<File> = withContext(Dispatchers.IO) {
        runCatching {
            val url = info.apkAssetUrl ?: throw IllegalStateException("Bản phát hành không đính kèm file .apk")
            val expected = info.expectedSha256 ?: throw IllegalStateException("Bị chặn: thiếu SHA-256 trong Release/SHA256SUMS, từ chối cài đặt không xác thực.")
            val req = Request.Builder().url(url).addHeader("User-Agent", "SmartVoucherAI-Android/7.0").get().build()
            val bytes = httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) throw IllegalStateException("Tải APK thất bại: HTTP ${resp.code}")
                resp.body?.bytes() ?: throw IllegalStateException("Tệp tải về rỗng")
            }
            if (!V7Engines.verifySha256(bytes, expected)) {
                throw SecurityException("Kiểm tra SHA-256 KHÔNG KHỚP! Đã hủy tệp tải về để bảo vệ thiết bị.")
            }
            val dir = File(context.cacheDir, "updates").apply { mkdirs() }
            val outFile = File(dir, info.apkAssetName ?: "SmartVoucherAI_V7_Update.apk")
            outFile.writeBytes(bytes)
            outFile
        }
    }

    suspend fun exportBackupJsonString(): String = withContext(Dispatchers.IO) {
        val s = storage.getSettings()
        val root = JSONObject().apply {
            put("schema", "smart_voucher_backup_v7")
            put("exportedAt", Instant.now().toString())
            put("appVersion", "7.0.1")
            put("settings", JSONObject().apply {
                put("themeMode", s.themeMode)
                put("dailyAiLimit", s.dailyAiLimit)
                put("geminiModel", s.geminiModel)
                put("aiLearningEnabled", s.aiLearningEnabled)
                put("priceDropAlertPercent", s.priceDropAlertPercent)
                put("securityBlockSuspiciousLinks", s.securityBlockSuspiciousLinks)
                put("reminderDefaultLeadMinutes", s.reminderDefaultLeadMinutes)
            })
            put("groups", JSONArray().apply {
                db.groupDao().getAll().forEach { g ->
                    put(JSONObject().apply {
                        put("id", g.id); put("zaloName", g.zaloName); put("displayName", g.displayName)
                        put("enabled", g.enabled); put("useGlobalPreferences", g.useGlobalPreferences)
                        put("customNeeds", g.customNeeds); put("createdAt", g.createdAt); put("updatedAt", g.updatedAt)
                    })
                }
            })
            put("preferences", JSONArray().apply {
                db.preferenceDao().getAll().forEach { p ->
                    put(JSONObject().apply {
                        put("id", p.id); put("name", p.name); put("naturalText", p.naturalText)
                        put("productName", p.productName); put("category", p.category); put("brand", p.brand)
                        put("maxPrice", p.maxPrice); put("minDiscountPercent", p.minDiscountPercent)
                        put("platform", p.platform); put("createdAt", p.createdAt); put("updatedAt", p.updatedAt)
                    })
                }
            })
            put("vouchers", JSONArray().apply {
                db.voucherDao().getRecent(500).forEach { v ->
                    put(JSONObject().apply {
                        put("id", v.id); put("productName", v.productName); put("category", v.category)
                        put("brand", v.brand); put("originalPrice", v.originalPrice); put("salePrice", v.salePrice)
                        put("discountPercent", v.discountPercent); put("voucherCode", v.voucherCode)
                        put("platform", v.platform); put("productUrl", v.productUrl)
                        put("receivedAt", v.receivedAt); put("sourceGroupId", v.sourceGroupId)
                        put("sourceGroupName", v.sourceGroupName); put("matchScore", v.matchScore)
                        put("analysisMethod", v.analysisMethod); put("confidence", v.confidence)
                        put("reason", v.reason); put("rawMessage", v.rawMessage)
                        put("contentHash", v.contentHash); put("updatedAt", v.updatedAt)
                    })
                }
            })
            put("wishlist", JSONArray().apply {
                db.wishlistDao().getAll().forEach { w ->
                    put(JSONObject().apply {
                        put("id", w.id); put("productName", w.productName); put("canonicalKey", w.canonicalKey)
                        put("brand", w.brand); put("category", w.category); put("targetPrice", w.targetPrice)
                        put("maxPrice", w.maxPrice); put("preferredPlatform", w.preferredPlatform)
                        put("notes", w.notes); put("createdAt", w.createdAt); put("updatedAt", w.updatedAt)
                    })
                }
            })
            put("budgets", JSONArray().apply {
                db.budgetDao().getAll().forEach { b ->
                    put(JSONObject().apply {
                        put("id", b.id); put("category", b.category); put("periodMonth", b.periodMonth)
                        put("monthlyLimit", b.monthlyLimit); put("spentEstimate", b.spentEstimate)
                        put("alertThresholdPercent", b.alertThresholdPercent); put("updatedAt", b.updatedAt)
                    })
                }
            })
        }
        root.toString(2)
    }

    suspend fun importBackupJsonString(raw: String): String = withContext(Dispatchers.IO) {
        val root = JSONObject(raw)
        val schema = root.optString("schema")
        if (!schema.startsWith("smart_voucher_backup")) {
            throw IllegalArgumentException("Tệp JSON không đúng cấu trúc sao lưu Smart Voucher AI.")
        }
        val now = Instant.now().toString()
        var importedVouchers = 0
        var importedGroups = 0
        root.optJSONArray("groups")?.let { arr ->
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val zn = o.optString("zaloName")
                if (zn.isBlank()) continue
                db.groupDao().upsert(
                    ZaloGroupEntity(
                        id = o.optString("id").ifBlank { "grp-${UUID.randomUUID().toString().take(8)}" },
                        zaloName = zn,
                        displayName = o.optString("displayName").ifBlank { zn },
                        enabled = o.optBoolean("enabled", true),
                        useGlobalPreferences = o.optBoolean("useGlobalPreferences", true),
                        customNeeds = o.optString("customNeeds"),
                        createdAt = o.optString("createdAt").ifBlank { now },
                        updatedAt = o.optString("updatedAt").ifBlank { now }
                    )
                )
                importedGroups++
            }
        }
        root.optJSONArray("vouchers")?.let { arr ->
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val pn = o.optString("productName")
                if (pn.isBlank()) continue
                val hash = o.optString("contentHash").ifBlank { TextAndFilterEngine.sha256("$pn|$i") }
                db.voucherDao().upsert(
                    VoucherEntity(
                        id = o.optString("id").ifBlank { "vch-${UUID.randomUUID().toString().take(8)}" },
                        productName = pn,
                        category = o.optString("category").ifBlank { "Khác" },
                        brand = o.optString("brand").takeIf { it.isNotBlank() },
                        originalPrice = if (o.isNull("originalPrice")) null else o.optLong("originalPrice"),
                        salePrice = if (o.isNull("salePrice")) null else o.optLong("salePrice"),
                        discountPercent = if (o.isNull("discountPercent")) null else o.optInt("discountPercent"),
                        voucherCode = o.optString("voucherCode").takeIf { it.isNotBlank() },
                        platform = o.optString("platform").takeIf { it.isNotBlank() },
                        productUrl = o.optString("productUrl").takeIf { it.isNotBlank() },
                        receivedAt = o.optString("receivedAt").ifBlank { now },
                        expiryDate = null,
                        sourceGroupId = o.optString("sourceGroupId").ifBlank { "import" },
                        sourceGroupName = o.optString("sourceGroupName").ifBlank { "Nhập sao lưu" },
                        matchScore = o.optDouble("matchScore", 0.7),
                        analysisMethod = o.optString("analysisMethod").ifBlank { "IMPORT" },
                        confidence = o.optDouble("confidence", 0.7),
                        reason = o.optString("reason").ifBlank { "Khôi phục từ sao lưu" },
                        rawMessage = o.optString("rawMessage").ifBlank { pn },
                        contentHash = hash,
                        updatedAt = o.optString("updatedAt").ifBlank { now }
                    )
                )
                importedVouchers++
            }
        }
        root.optJSONArray("wishlist")?.let { arr ->
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val pn = o.optString("productName")
                if (pn.isBlank()) continue
                db.wishlistDao().upsert(
                    WishlistItemEntity(
                        id = o.optString("id").ifBlank { "wsh-${UUID.randomUUID().toString().take(8)}" },
                        productName = pn,
                        canonicalKey = o.optString("canonicalKey").ifBlank { V7Engines.canonicalizeProductName(pn).first },
                        brand = o.optString("brand").takeIf { it.isNotBlank() },
                        category = o.optString("category").ifBlank { "Khác" },
                        targetPrice = if (o.isNull("targetPrice")) null else o.optLong("targetPrice"),
                        maxPrice = if (o.isNull("maxPrice")) null else o.optLong("maxPrice"),
                        preferredPlatform = o.optString("preferredPlatform").takeIf { it.isNotBlank() },
                        notes = o.optString("notes"),
                        createdAt = o.optString("createdAt").ifBlank { now },
                        updatedAt = o.optString("updatedAt").ifBlank { now }
                    )
                )
            }
        }
        "Đã khôi phục $importedGroups nhóm & $importedVouchers voucher (không chứa bí mật)."
    }

    suspend fun exportVouchersCsv(): String = withContext(Dispatchers.IO) {
        val list = db.voucherDao().getRecent(500)
        val sb = StringBuilder("productName,category,brand,salePrice,discountPercent,voucherCode,platform,productUrl,sourceGroupName,receivedAt\n")
        fun esc(v: String?) = "\"${(v ?: "").replace("\"", "\"\"")}\""
        for (v in list) {
            sb.append(
                listOf(
                    esc(v.productName),
                    esc(v.category),
                    esc(v.brand),
                    v.salePrice?.toString() ?: "",
                    v.discountPercent?.toString() ?: "",
                    esc(v.voucherCode),
                    esc(v.platform),
                    esc(v.productUrl),
                    esc(v.sourceGroupName),
                    esc(v.receivedAt)
                ).joinToString(",")
            ).append('\n')
        }
        sb.toString()
    }

    suspend fun writeBackupToUri(uri: Uri, content: String): Boolean = withContext(Dispatchers.IO) {
        context.contentResolver.openOutputStream(uri)?.use { out ->
            out.write(content.toByteArray(Charsets.UTF_8))
            true
        } ?: false
    }

    suspend fun readTextFromUri(uri: Uri): String = withContext(Dispatchers.IO) {
        context.contentResolver.openInputStream(uri)?.use { inp ->
            inp.readBytes().toString(Charsets.UTF_8)
        }.orEmpty()
    }

    suspend fun enqueueVoucherSync(v: VoucherEntity) {
        val now = Instant.now().toString()
        val payload = JSONObject()
            .put("id", v.id)
            .put("product_name", v.productName)
            .put("category", v.category)
            .put("brand", v.brand)
            .put("original_price", v.originalPrice)
            .put("sale_price", v.salePrice)
            .put("discount_percent", v.discountPercent)
            .put("voucher_code", v.voucherCode)
            .put("platform", v.platform)
            .put("product_url", v.productUrl)
            .put("received_at", v.receivedAt)
            .put("source_group_id", v.sourceGroupId)
            .put("source_group_name", v.sourceGroupName)
            .put("match_score", v.matchScore)
            .put("analysis_method", v.analysisMethod)
            .put("confidence", v.confidence)
            .put("reason", v.reason)
            .put("raw_message", v.rawMessage)
            .put("content_hash", v.contentHash)
            .put("updated_at", v.updatedAt)

        db.syncQueueDao().enqueue(
            SyncQueueEntity(
                id = "vouchers:${v.contentHash}",
                entityType = "vouchers",
                entityId = v.contentHash,
                operation = "UPSERT",
                payloadJson = payload.toString(),
                createdAt = now,
                updatedAt = now
            )
        )
        scheduleBackgroundSync()
    }

    fun scheduleBackgroundSync() {
        val req = OneTimeWorkRequestBuilder<SyncWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork("smart_voucher_sync", ExistingWorkPolicy.KEEP, req)
    }

    suspend fun wipeAllPersonalData() {
        storage.clearSecrets()
        db.groupDao().clearAll()
        db.preferenceDao().clearAll()
        db.voucherDao().clearAll()
        db.notificationDao().clearAll()
        db.usageDao().clearUsage()
        db.usageDao().clearCache()
        db.syncQueueDao().clearAll()
        db.logDao().clearAll()
        db.discoveredGroupDao().clearAll()
        db.priceHistoryDao().clearAll()
        db.wishlistDao().clearAll()
        db.reminderDao().getAll().forEach { ReminderWorker.cancel(context, it.id) }
        db.reminderDao().clearAll()
        db.aiLearningDao().clearAll()
        db.budgetDao().clearAll()
        db.tombstoneDao().clearAll()
        db.securityScanDao().clearAll()
        storage.updateSettings {
            AppSettingsState(onboardingCompleted = true, deviceId = it.deviceId)
        }
    }
}
