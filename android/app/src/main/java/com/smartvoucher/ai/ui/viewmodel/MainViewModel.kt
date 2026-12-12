package com.smartvoucher.ai.ui.viewmodel

import android.app.Application
import android.content.ComponentName
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import com.smartvoucher.ai.SmartVoucherApp
import com.smartvoucher.ai.data.local.*
import com.smartvoucher.ai.data.remote.FirestoreProbeResult
import com.smartvoucher.ai.data.remote.GeminiConnectionTestResult
import com.smartvoucher.ai.domain.*
import com.smartvoucher.ai.service.ZaloNotificationListener
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.util.UUID

class MainViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as SmartVoucherApp
    private val repo = app.repository
    private val db = app.db
    val storage = repo.storage

    val settings: StateFlow<AppSettingsState> = storage.settingsFlow.stateIn(
        viewModelScope, SharingStarted.Eagerly, AppSettingsState()
    )
    val groups: StateFlow<List<ZaloGroupEntity>> = db.groupDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val discoveredGroups: StateFlow<List<DiscoveredGroupEntity>> = db.discoveredGroupDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val preferences: StateFlow<List<ShoppingPreferenceEntity>> = db.preferenceDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val vouchers: StateFlow<List<VoucherEntity>> = db.voucherDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val favorites: StateFlow<List<VoucherEntity>> = db.voucherDao().observeFavorites().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val favoriteIds: StateFlow<Set<String>> = db.voucherDao().observeFavoriteIds()
        .map { list -> list.map { it.voucherId }.toSet() }
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptySet())
    val notifications: StateFlow<List<NotificationLogEntity>> = db.notificationDao().observeRecent().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val todayUsage: StateFlow<AiUsageEntity?> = db.usageDao().observeByDate(LocalDate.now().toString()).stateIn(
        viewModelScope, SharingStarted.Eagerly, null
    )
    val pendingSyncCount: StateFlow<Int> = db.syncQueueDao().observePendingCount().stateIn(
        viewModelScope, SharingStarted.Eagerly, 0
    )
    val recentLogs: StateFlow<List<AppLogEntity>> = db.logDao().observeRecent().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )

    // V7.0 StateFlows
    val priceHistory: StateFlow<List<PriceHistoryEntity>> = db.priceHistoryDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val priceSummaries: StateFlow<List<ProductPriceSummary>> = priceHistory
        .map { V7Engines.summarizePriceGroups(it) }
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())
    val wishlistItems: StateFlow<List<WishlistItemEntity>> = db.wishlistDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val reminders: StateFlow<List<ReminderEntity>> = db.reminderDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val budgets: StateFlow<List<BudgetEntity>> = db.budgetDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val aiLearningEvents: StateFlow<List<AiLearningEventEntity>> = db.aiLearningDao().observeAll().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )
    val recommendations: StateFlow<List<RecommendationItem>> = combine(
        vouchers, aiLearningEvents, settings
    ) { v, e, s ->
        V7Engines.recommendVouchers(v, e, s)
    }.stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())
    val securityScans: StateFlow<List<SecurityScanEntity>> = db.securityScanDao().observeRecent().stateIn(
        viewModelScope, SharingStarted.Eagerly, emptyList()
    )

    private val _statusBanner = MutableStateFlow<String?>(null)
    val statusBanner: StateFlow<String?> = _statusBanner.asStateFlow()

    private val _availableModels = MutableStateFlow<List<String>>(emptyList())
    val availableModels: StateFlow<List<String>> = _availableModels.asStateFlow()

    private val _ocrText = MutableStateFlow("")
    val ocrText: StateFlow<String> = _ocrText.asStateFlow()

    private val _ocrAnalysis = MutableStateFlow<AnalysisOutput?>(null)
    val ocrAnalysis: StateFlow<AnalysisOutput?> = _ocrAnalysis.asStateFlow()

    private val _devices = MutableStateFlow<List<Map<String, Any?>>>(emptyList())
    val devices: StateFlow<List<Map<String, Any?>>> = _devices.asStateFlow()

    private val _geminiTestResult = MutableStateFlow<GeminiConnectionTestResult?>(null)
    val geminiTestResult: StateFlow<GeminiConnectionTestResult?> = _geminiTestResult.asStateFlow()

    private val _firestoreProbeResult = MutableStateFlow<FirestoreProbeResult?>(null)
    val firestoreProbeResult: StateFlow<FirestoreProbeResult?> = _firestoreProbeResult.asStateFlow()

    private val _diagnosticReport = MutableStateFlow("")
    val diagnosticReport: StateFlow<String> = _diagnosticReport.asStateFlow()

    private val _isBusy = MutableStateFlow(false)
    val isBusy: StateFlow<Boolean> = _isBusy.asStateFlow()

    private val _assistantMessages = MutableStateFlow<List<Triple<String, String, String>>>(emptyList())
    val assistantMessages: StateFlow<List<Triple<String, String, String>>> = _assistantMessages.asStateFlow()

    private val _latestScanReport = MutableStateFlow<SecurityScanReport?>(null)
    val latestScanReport: StateFlow<SecurityScanReport?> = _latestScanReport.asStateFlow()

    private val _updateReleaseInfo = MutableStateFlow<UpdateReleaseInfo?>(null)
    val updateReleaseInfo: StateFlow<UpdateReleaseInfo?> = _updateReleaseInfo.asStateFlow()

    private val _verifiedApkFile = MutableStateFlow<File?>(null)
    val verifiedApkFile: StateFlow<File?> = _verifiedApkFile.asStateFlow()

    init {
        viewModelScope.launch {
            repo.initMigrationAndCleanup()
        }
    }

    fun clearBanner() {
        _statusBanner.value = null
    }

    fun showMessage(msg: String) {
        _statusBanner.value = msg
    }

    fun isNotificationAccessGranted(context: Context): Boolean {
        val enabled = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners").orEmpty()
        val cn = ComponentName(context, ZaloNotificationListener::class.java).flattenToString()
        return cn in enabled || context.packageName in enabled
    }

    fun isIgnoringBatteryOptimizations(context: Context): Boolean {
        val pm = context.getSystemService(PowerManager::class.java)
        return pm?.isIgnoringBatteryOptimizations(context.packageName) ?: false
    }

    fun operatingMode(s: AppSettingsState = settings.value): String {
        val hasGemKey = storage.hasGeminiKey()
        val hasFbSession = storage.hasFirebaseSession() && s.firebaseUid.isNotBlank()
        return TextAndFilterEngine.computeOperatingMode(
            aiEnabled = s.aiEnabled,
            hasGeminiKey = hasGemKey,
            firebaseEnabled = s.firebaseEnabled,
            firebaseSignedIn = hasFbSession
        )
    }

    fun operatingModeLabel(s: AppSettingsState = settings.value): String = when (operatingMode(s)) {
        "FULL" -> "Đầy đủ (Offline + Gemini + Firebase)"
        "GEMINI" -> "Offline + Gemini AI"
        "FIREBASE" -> "Offline + Firebase Sync"
        else -> "Offline Hoàn toàn"
    }

    fun completeOnboarding() {
        viewModelScope.launch { storage.updateSettings { it.copy(onboardingCompleted = true) } }
    }

    fun saveGroup(
        existing: ZaloGroupEntity?,
        zaloName: String,
        displayName: String,
        enabled: Boolean,
        useGlobal: Boolean,
        customNeeds: String,
        priorityKeywords: String,
        excludeKeywords: String,
        priorityLevel: String
    ) {
        if (zaloName.isBlank()) return
        val now = Instant.now().toString()
        viewModelScope.launch {
            val id = existing?.id ?: "grp-${UUID.randomUUID().toString().take(10)}"
            db.tombstoneDao().remove("groups", id)
            db.groupDao().upsert(
                ZaloGroupEntity(
                    id = id,
                    zaloName = zaloName.trim(),
                    displayName = displayName.trim().ifBlank { zaloName.trim() },
                    enabled = enabled,
                    useGlobalPreferences = useGlobal,
                    customNeeds = customNeeds.trim(),
                    priorityKeywordsJson = JSONArray(priorityKeywords.split(",").map { it.trim() }.filter { it.isNotBlank() }).toString(),
                    excludeKeywordsJson = JSONArray(excludeKeywords.split(",").map { it.trim() }.filter { it.isNotBlank() }).toString(),
                    priorityLevel = priorityLevel,
                    createdAt = existing?.createdAt ?: now,
                    updatedAt = now
                )
            )
            _statusBanner.value = "Đã lưu nhóm '${zaloName.trim()}'"
        }
    }

    fun toggleGroup(g: ZaloGroupEntity) {
        viewModelScope.launch {
            db.groupDao().upsert(g.copy(enabled = !g.enabled, updatedAt = Instant.now().toString()))
        }
    }

    fun cloneGroup(g: ZaloGroupEntity) {
        val now = Instant.now().toString()
        viewModelScope.launch {
            db.groupDao().upsert(
                g.copy(
                    id = "grp-${UUID.randomUUID().toString().take(10)}",
                    zaloName = "${g.zaloName} (Bản sao)",
                    displayName = "${g.displayName} (Bản sao)",
                    createdAt = now,
                    updatedAt = now
                )
            )
            _statusBanner.value = "Đã sao chép cấu hình nhóm"
        }
    }

    fun deleteGroup(id: String) {
        viewModelScope.launch {
            repo.deleteGroupWithSync(id)
            _statusBanner.value = "Đã xóa nhóm (đã tạo tombstone đồng bộ)"
        }
    }

    fun addNaturalPreference(naturalText: String) {
        if (naturalText.isBlank()) return
        viewModelScope.launch {
            val parsed = TextAndFilterEngine.parseNaturalPreference(naturalText)
            for (p in parsed) db.preferenceDao().upsert(p)
            _statusBanner.value = "Đã phân tích và thêm ${parsed.size} nhu cầu mua sắm"
        }
    }

    fun deletePreference(id: String) {
        viewModelScope.launch { repo.deletePreferenceWithSync(id) }
    }

    fun toggleFavorite(voucherId: String) {
        viewModelScope.launch {
            val v = vouchers.value.firstOrNull { it.id == voucherId }
            if (v != null) {
                repo.toggleFavoriteWithSync(v)
            } else {
                if (db.voucherDao().isFavorite(voucherId)) db.voucherDao().removeFavorite(voucherId)
                else db.voucherDao().addFavorite(FavoriteEntity(voucherId, Instant.now().toString()))
            }
        }
    }

    fun deleteVoucher(voucherId: String) {
        viewModelScope.launch {
            val v = vouchers.value.firstOrNull { it.id == voucherId }
            if (v != null) repo.deleteVoucherWithSync(v) else db.voucherDao().deleteById(voucherId)
            _statusBanner.value = "Đã xóa voucher (kèm tombstone đồng bộ)"
        }
    }

    // ==================== V7.0 Actions ====================

    fun scanUrlSecurity(url: String): SecurityScanReport {
        val report = V7Engines.scanUrl(url)
        _latestScanReport.value = report
        viewModelScope.launch {
            db.securityScanDao().insert(
                SecurityScanEntity(
                    id = "sec-${UUID.randomUUID().toString().take(10)}",
                    targetUrl = report.targetUrl,
                    domain = report.domain,
                    riskLevel = report.riskLevel,
                    flagsJson = JSONArray(report.flags).toString(),
                    recommendations = report.recommendations,
                    blockedAutoOpen = settings.value.securityBlockSuspiciousLinks && report.blockedAutoOpen,
                    scannedAt = Instant.now().toString()
                )
            )
        }
        return report
    }

    fun evaluateUrlForOpen(url: String): SecurityScanReport {
        return scanUrlSecurity(url)
    }

    fun addWishlistItem(
        productName: String,
        brand: String,
        category: String,
        targetPriceText: String,
        maxPriceText: String,
        platform: String,
        notes: String
    ) {
        if (productName.isBlank()) return
        val now = Instant.now().toString()
        val target = targetPriceText.filter(Char::isDigit).toLongOrNull()
        val maxP = maxPriceText.filter(Char::isDigit).toLongOrNull()
        val (cKey, display) = V7Engines.canonicalizeProductName(productName, brand.ifBlank { null })
        viewModelScope.launch {
            db.wishlistDao().upsert(
                WishlistItemEntity(
                    id = "wsh-${UUID.randomUUID().toString().take(10)}",
                    productName = display,
                    canonicalKey = cKey,
                    brand = brand.trim().ifBlank { null },
                    category = category.ifBlank { "Khác" },
                    targetPrice = target,
                    maxPrice = maxP,
                    preferredPlatform = platform.trim().ifBlank { null },
                    notes = notes.trim(),
                    notifyOnDrop = true,
                    createdAt = now,
                    updatedAt = now
                )
            )
            _statusBanner.value = "Đã thêm '$display' vào Wishlist"
        }
    }

    fun deleteWishlistItem(id: String) {
        viewModelScope.launch {
            repo.deleteWishlistWithSync(id)
            _statusBanner.value = "Đã xóa khỏi Wishlist"
        }
    }

    fun upsertBudget(category: String, limitText: String, spentText: String) {
        val limit = limitText.filter(Char::isDigit).toLongOrNull() ?: return
        val spent = spentText.filter(Char::isDigit).toLongOrNull() ?: 0L
        val month = LocalDate.now().toString().take(7)
        val cat = category.ifBlank { "Tổng hợp" }
        val now = Instant.now().toString()
        viewModelScope.launch {
            val existing = db.budgetDao().find(cat, month)
            db.budgetDao().upsert(
                BudgetEntity(
                    id = existing?.id ?: "bud-${UUID.randomUUID().toString().take(10)}",
                    category = cat,
                    periodMonth = month,
                    monthlyLimit = limit,
                    spentEstimate = if (spent > 0) spent else (existing?.spentEstimate ?: 0L),
                    alertThresholdPercent = 80,
                    updatedAt = now
                )
            )
            _statusBanner.value = "Đã lưu ngân sách '$cat' ($month)"
        }
    }

    fun deleteBudget(id: String) {
        viewModelScope.launch { repo.deleteBudgetWithSync(id) }
    }

    fun createReminder(title: String, message: String, leadMinutes: Int, voucherId: String? = null) {
        viewModelScope.launch {
            repo.createReminder(title, message, leadMinutes, voucherId)
            _statusBanner.value = "Đã hẹn nhắc sau $leadMinutes phút"
        }
    }

    fun cancelReminder(id: String) {
        viewModelScope.launch {
            repo.cancelReminder(id)
            _statusBanner.value = "Đã hủy nhắc nhở"
        }
    }

    fun deleteReminder(id: String) {
        viewModelScope.launch { repo.deleteReminderWithSync(id) }
    }

    fun recordVoucherFeedback(voucher: VoucherEntity, action: String) {
        viewModelScope.launch {
            repo.recordAiFeedback(voucher, action)
            val label = when (action) {
                "PURCHASED" -> "Đã mua (đã cộng ngân sách nếu có)"
                "NOT_INTERESTED" -> "Không quan tâm"
                "FAVORITE" -> "Yêu thích"
                else -> "Bỏ qua"
            }
            _statusBanner.value = "Đã ghi nhận phản hồi AI Learning: $label"
        }
    }

    fun saveAiLearningSettings(
        enabled: Boolean,
        wBrand: Double,
        wCategory: Double,
        wPrice: Double,
        wFeedback: Double
    ) {
        viewModelScope.launch {
            storage.updateSettings {
                it.copy(
                    aiLearningEnabled = enabled,
                    weightBrand = wBrand,
                    weightCategory = wCategory,
                    weightPrice = wPrice,
                    weightFeedback = wFeedback
                )
            }
            _statusBanner.value = "Đã lưu trọng số AI Learning"
        }
    }

    fun clearAiLearningHistory() {
        viewModelScope.launch {
            db.aiLearningDao().clearAll()
            _statusBanner.value = "Đã xóa toàn bộ lịch sử học sở thích AI"
        }
    }

    fun askShoppingAssistant(question: String) {
        if (question.isBlank()) return
        viewModelScope.launch {
            _isBusy.value = true
            try {
                val (mode, answer) = repo.askShoppingAssistant(question.trim())
                _assistantMessages.value = _assistantMessages.value + Triple(question.trim(), mode, answer)
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun clearAssistantHistory() {
        _assistantMessages.value = emptyList()
    }

    fun checkGitHubUpdate() {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                val res = repo.checkGitHubUpdate("7.0.1")
                res.onSuccess {
                    _updateReleaseInfo.value = it
                    _statusBanner.value = if (it.hasUpdate) "Có bản mới ${it.latestVersion}" else "Bạn đang ở bản mới nhất (${it.currentVersion})"
                }.onFailure {
                    _statusBanner.value = "Kiểm tra cập nhật thất bại: ${it.message}"
                }
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun downloadAndVerifyUpdateApk(info: UpdateReleaseInfo) {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                val res = repo.downloadAndVerifyApk(info)
                res.onSuccess { f ->
                    _verifiedApkFile.value = f
                    _statusBanner.value = "Đã tải và xác minh SHA-256 thành công: ${f.name}"
                }.onFailure {
                    _verifiedApkFile.value = null
                    _statusBanner.value = it.message ?: "Xác minh bản cập nhật thất bại"
                }
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun exportBackupJsonToUri(uri: Uri) {
        viewModelScope.launch {
            val content = repo.exportBackupJsonString()
            val ok = repo.writeBackupToUri(uri, content)
            _statusBanner.value = if (ok) "Đã xuất sao lưu JSON sạch (không chứa API Key)" else "Lỗi ghi tệp sao lưu"
        }
    }

    fun importBackupJsonFromUri(uri: Uri) {
        viewModelScope.launch {
            runCatching {
                val raw = repo.readTextFromUri(uri)
                repo.importBackupJsonString(raw)
            }.onSuccess { msg ->
                _statusBanner.value = msg
            }.onFailure { e ->
                _statusBanner.value = "Lỗi khôi phục JSON: ${e.message}"
            }
        }
    }

    fun exportVouchersCsvToUri(uri: Uri) {
        viewModelScope.launch {
            val csv = repo.exportVouchersCsv()
            val ok = repo.writeBackupToUri(uri, csv)
            _statusBanner.value = if (ok) "Đã xuất danh sách voucher CSV" else "Lỗi xuất CSV"
        }
    }

    fun runOcrOnUri(uri: Uri) {
        try {
            val img = InputImage.fromFilePath(app, uri)
            TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
                .process(img)
                .addOnSuccessListener { result ->
                    _ocrText.value = result.text
                    if (result.text.isBlank()) {
                        _statusBanner.value = "Không nhận diện được chữ trong ảnh"
                    }
                }
                .addOnFailureListener { e ->
                    _statusBanner.value = "Lỗi ML Kit OCR: ${e.message}"
                }
        } catch (e: Exception) {
            _statusBanner.value = "Không đọc được ảnh: ${e.message}"
        }
    }

    fun updateOcrText(text: String) {
        _ocrText.value = text
    }

    fun analyzeOcrText(text: String) {
        if (text.isBlank()) return
        viewModelScope.launch {
            val (status, voucher, analysis) = repo.processIncomingMessage(
                sourceApp = "OCR-Manual",
                title = "Ảnh OCR thủ công",
                content = text,
                bypassGroupCheck = true
            )
            _ocrAnalysis.value = analysis
            _statusBanner.value = if (voucher != null) "Đã lưu voucher từ OCR (${voucher.productName})" else "Kết quả OCR: $status"
        }
    }

    fun runSampleTest(groupName: String, message: String) {
        if (groupName.isBlank() || message.isBlank()) return
        viewModelScope.launch {
            val (status, voucher, _) = repo.processIncomingMessage(
                sourceApp = "com.zing.zalo",
                title = groupName,
                content = message,
                notificationKey = "sample-${System.currentTimeMillis()}"
            )
            _statusBanner.value = if (voucher != null) {
                "Khớp mẫu ($status): ${voucher.productName} (${voucher.analysisMethod})"
            } else {
                "Kết quả lọc mẫu: $status"
            }
        }
    }

    fun saveGeminiConfig(apiKey: String, model: String, aiEnabled: Boolean, dailyLimit: Int) {
        viewModelScope.launch {
            storage.setSecret("gemini_api_key", apiKey.trim())
            storage.updateSettings {
                it.copy(
                    aiEnabled = aiEnabled,
                    geminiModel = model.trim().ifBlank { "gemini-2.5-flash-lite" },
                    dailyAiLimit = dailyLimit.coerceIn(0, 100)
                )
            }
            _statusBanner.value = "Đã lưu cấu hình Gemini vào Android Keystore"
        }
    }

    fun loadGeminiModels(apiKey: String) {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                val (ok, msg, models) = repo.gemini.testConnectionAndListModels(apiKey)
                if (models.isNotEmpty()) _availableModels.value = models
                _statusBanner.value = msg
                if (ok && apiKey.isNotBlank()) storage.setSecret("gemini_api_key", apiKey.trim())
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun testGeminiConnection(apiKey: String) {
        loadGeminiModels(apiKey)
    }

    fun testGeminiFull(apiKey: String, model: String) {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                val result = repo.gemini.testConnectionFull(
                    apiKeyInput = apiKey.trim().ifBlank { null },
                    modelOverride = model.trim().ifBlank { null }
                )
                _geminiTestResult.value = result
                if (result.models.isNotEmpty()) _availableModels.value = result.models
                if (result.ok && apiKey.isNotBlank()) {
                    storage.setSecret("gemini_api_key", apiKey.trim())
                }
                _statusBanner.value = result.message
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun deleteGeminiKey() {
        viewModelScope.launch {
            storage.setSecret("gemini_api_key", "")
            _geminiTestResult.value = null
            _availableModels.value = emptyList()
            storage.updateSettings {
                it.copy(geminiLastStatus = "not_tested", geminiLastLatencyMs = 0, geminiLastError = "")
            }
            _statusBanner.value = "Đã xóa Gemini API Key khỏi Android Keystore"
        }
    }

    fun importFirebaseConfigSnippet(raw: String): TextAndFilterEngine.FirebaseConfigSnippet? {
        return TextAndFilterEngine.parseFirebaseConfigSnippet(raw)
    }

    fun validateFirebaseConfig(
        projectId: String,
        webKey: String,
        appId: String = "",
        authDomain: String = ""
    ): Pair<Boolean, String> {
        return repo.firebase.validateConfig(projectId, webKey, appId, authDomain)
    }

    fun saveFirebaseConfig(
        enabled: Boolean,
        autoSync: Boolean,
        projectId: String,
        webKey: String,
        appId: String = settings.value.firebaseAppId,
        authDomain: String = settings.value.firebaseAuthDomain,
        deviceName: String = settings.value.deviceName
    ) {
        viewModelScope.launch {
            storage.updateSettings {
                it.copy(
                    firebaseEnabled = enabled,
                    firebaseAutoSync = autoSync,
                    firebaseProjectId = projectId.trim(),
                    firebaseWebApiKey = webKey.trim(),
                    firebaseAppId = appId.trim(),
                    firebaseAuthDomain = authDomain.trim(),
                    deviceName = deviceName.trim().ifBlank { "${Build.MANUFACTURER} ${Build.MODEL}" }
                )
            }
            _statusBanner.value = "Đã lưu cấu hình Firebase"
        }
    }

    fun syncNow() {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                _statusBanner.value = repo.firebase.syncAll()
            } catch (e: Exception) {
                _statusBanner.value = "Đồng bộ thất bại: ${e.message}"
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun saveFirebaseConfigAndSync(
        enabled: Boolean,
        autoSync: Boolean,
        projectId: String,
        webKey: String,
        appId: String = settings.value.firebaseAppId,
        authDomain: String = settings.value.firebaseAuthDomain,
        deviceName: String = settings.value.deviceName
    ) {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                storage.updateSettings {
                    it.copy(
                        firebaseEnabled = enabled,
                        firebaseAutoSync = autoSync,
                        firebaseProjectId = projectId.trim(),
                        firebaseWebApiKey = webKey.trim(),
                        firebaseAppId = appId.trim(),
                        firebaseAuthDomain = authDomain.trim(),
                        deviceName = deviceName.trim().ifBlank { "${Build.MANUFACTURER} ${Build.MODEL}" }
                    )
                }
                _statusBanner.value = repo.firebase.syncAll()
            } catch (e: Exception) {
                _statusBanner.value = "Đồng bộ thất bại: ${e.message}"
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun testFirestoreConnection() {
        viewModelScope.launch {
            _isBusy.value = true
            try {
                val res = repo.firebase.testFirestoreConnection()
                _firestoreProbeResult.value = res
                _statusBanner.value = res.message
            } finally {
                _isBusy.value = false
            }
        }
    }

    fun clearFirebaseLocalConfig() {
        viewModelScope.launch {
            repo.firebase.clearLocalConfig()
            _firestoreProbeResult.value = null
            _devices.value = emptyList()
            _statusBanner.value = "Đã xóa cấu hình Firebase cục bộ"
        }
    }

    fun signIn(email: String, pass: String, onSuccess: () -> Unit = {}) {
        viewModelScope.launch {
            try {
                repo.firebase.signIn(email, pass)
                _statusBanner.value = "Đăng nhập Firebase thành công"
                onSuccess()
            } catch (e: Exception) {
                _statusBanner.value = "Lỗi đăng nhập: ${e.message}"
            }
        }
    }

    fun signUp(email: String, pass: String, onSuccess: () -> Unit = {}) {
        viewModelScope.launch {
            try {
                repo.firebase.signUp(email, pass)
                _statusBanner.value = "Đăng ký Firebase thành công"
                onSuccess()
            } catch (e: Exception) {
                _statusBanner.value = "Lỗi đăng ký: ${e.message}"
            }
        }
    }

    fun resetPassword(email: String) {
        viewModelScope.launch {
            try {
                repo.firebase.sendPasswordReset(email)
                _statusBanner.value = "Đã gửi email đặt lại mật khẩu"
            } catch (e: Exception) {
                _statusBanner.value = "Lỗi gửi email: ${e.message}"
            }
        }
    }

    fun signOut() {
        viewModelScope.launch {
            repo.firebase.signOut()
            _statusBanner.value = "Đã đăng xuất Firebase"
        }
    }

    fun loadDevices() {
        viewModelScope.launch {
            try {
                _devices.value = repo.firebase.listDevices()
            } catch (e: Exception) {
                _statusBanner.value = "Không tải được danh sách thiết bị: ${e.message}"
            }
        }
    }

    fun updateGeneralSettings(
        appEnabled: Boolean,
        themeMode: String,
        sound: Boolean,
        vibrate: Boolean,
        dndEnabled: Boolean,
        dndStart: String,
        dndEnd: String,
        suppressNativeZaloNotification: Boolean,
        securityBlockSuspiciousLinks: Boolean = settings.value.securityBlockSuspiciousLinks
    ) {
        viewModelScope.launch {
            storage.updateSettings {
                it.copy(
                    appEnabled = appEnabled,
                    themeMode = themeMode,
                    notifySound = sound,
                    notifyVibrate = vibrate,
                    dndEnabled = dndEnabled,
                    dndStart = dndStart,
                    dndEnd = dndEnd,
                    suppressNativeZaloNotification = suppressNativeZaloNotification,
                    securityBlockSuspiciousLinks = securityBlockSuspiciousLinks
                )
            }
            _statusBanner.value = "Đã lưu cài đặt chung"
        }
    }

    fun resetConfigDefaults() {
        viewModelScope.launch {
            storage.updateSettings { curr ->
                AppSettingsState(
                    onboardingCompleted = curr.onboardingCompleted,
                    deviceId = curr.deviceId,
                    deviceName = "${Build.MANUFACTURER} ${Build.MODEL}"
                )
            }
            _statusBanner.value = "Đã khôi phục cài đặt mặc định (giữ nguyên voucher & nhóm đã lưu)"
        }
    }

    fun refreshDiagnosticReport(context: Context) {
        viewModelScope.launch {
            val s = settings.value
            val gemKey = storage.getSecret("gemini_api_key")
            val fbRef = storage.getSecret("firebase_refresh_token")
            val fbId = storage.getSecret("firebase_id_token")
            val secrets = listOf(gemKey, fbRef, fbId, s.firebaseWebApiKey, s.firebaseEmail)
                .filter { it.length >= 4 }

            val report = JSONObject().apply {
                put("appVersion", "7.0.1")
                put("platform", "Android ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})")
                put("device", "${Build.MANUFACTURER} ${Build.MODEL}")
                put("operatingMode", operatingMode(s))
                put("operatingModeLabel", operatingModeLabel(s))
                put("notificationListenerGranted", isNotificationAccessGranted(context))
                put("ignoringBatteryOptimization", isIgnoringBatteryOptimizations(context))
                put("groupsCount", groups.value.size)
                put("preferencesCount", preferences.value.size)
                put("vouchersCount", vouchers.value.size)
                put("wishlistCount", wishlistItems.value.size)
                put("priceHistoryCount", priceHistory.value.size)
                put("remindersCount", reminders.value.size)
                put("pendingSyncCount", pendingSyncCount.value)
                put("gemini", JSONObject().apply {
                    put("aiEnabled", s.aiEnabled)
                    put("hasApiKey", gemKey.isNotBlank())
                    put("model", s.geminiModel)
                    put("dailyAiLimit", s.dailyAiLimit)
                    put("todayCalls", todayUsage.value?.callCount ?: 0)
                    put("lastStatus", s.geminiLastStatus)
                    put("lastLatencyMs", s.geminiLastLatencyMs)
                    put("lastError", TextAndFilterEngine.sanitizeSecrets(s.geminiLastError, secrets))
                })
                put("firebase", JSONObject().apply {
                    put("enabled", s.firebaseEnabled)
                    put("projectId", s.firebaseProjectId)
                    put("hasSession", storage.hasFirebaseSession() && s.firebaseUid.isNotBlank())
                    put("lastStatus", s.firebaseLastStatus)
                    put("lastSyncAt", s.lastSyncAt)
                })
                val errs = JSONArray()
                for (log in recentLogs.value.take(10)) {
                    errs.put("${log.createdAt} [${log.level}] ${log.component}: ${TextAndFilterEngine.sanitizeSecrets(log.message, secrets)}")
                }
                put("recentLogs", errs)
            }
            _diagnosticReport.value = TextAndFilterEngine.sanitizeSecrets(report.toString(2), secrets)
        }
    }

    fun wipeAllData() {
        viewModelScope.launch {
            repo.wipeAllPersonalData()
            _availableModels.value = emptyList()
            _ocrText.value = ""
            _ocrAnalysis.value = null
            _devices.value = emptyList()
            _geminiTestResult.value = null
            _firestoreProbeResult.value = null
            _diagnosticReport.value = ""
            _assistantMessages.value = emptyList()
            _latestScanReport.value = null
            _updateReleaseInfo.value = null
            _verifiedApkFile.value = null
            _statusBanner.value = "Đã xóa toàn bộ dữ liệu cá nhân"
        }
    }
}
