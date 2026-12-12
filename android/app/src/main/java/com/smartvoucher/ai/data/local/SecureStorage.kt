package com.smartvoucher.ai.data.local

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.doublePreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.smartvoucher.ai.domain.TextAndFilterEngine
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import java.time.Instant
import java.util.UUID

private val Context.settingsDataStore by preferencesDataStore(name = "smart_voucher_v6_prefs")

data class AppSettingsState(
    val onboardingCompleted: Boolean = false,
    val appEnabled: Boolean = true,
    val aiEnabled: Boolean = true,
    val geminiModel: String = "gemini-2.5-flash-lite",
    val dailyAiLimit: Int = 30,
    val geminiLastStatus: String = "not_tested",
    val geminiLastLatencyMs: Int = 0,
    val geminiLastError: String = "",
    val themeMode: String = "system", // light | dark | system
    val notifySound: Boolean = true,
    val notifyVibrate: Boolean = true,
    val suppressNativeZaloNotification: Boolean = false,
    val dndEnabled: Boolean = false,
    val dndStart: String = "23:00",
    val dndEnd: String = "07:00",
    val firebaseEnabled: Boolean = false,
    val firebaseAutoSync: Boolean = true,
    val firebaseProjectId: String = "",
    val firebaseWebApiKey: String = "",
    val firebaseAppId: String = "",
    val firebaseAuthDomain: String = "",
    val firebaseEmail: String = "",
    val firebaseUid: String = "",
    val firebaseLastStatus: String = "not_tested",
    val lastSyncAt: String = "",
    val deviceId: String = "",
    val deviceName: String = "${Build.MANUFACTURER} ${Build.MODEL}",
    val fallbackKeywords: String = "giày,dép,sneaker,sandal,dầu gội,chăm sóc tóc,quần áo,áo thun,áo khoác,quần jean",
    // V7.0 Full Edition settings
    val aiLearningEnabled: Boolean = true,
    val weightBrand: Double = 0.30,
    val weightCategory: Double = 0.25,
    val weightPrice: Double = 0.25,
    val weightFeedback: Double = 0.20,
    val priceDropAlertPercent: Int = 15,
    val securityBlockSuspiciousLinks: Boolean = true,
    val reminderDefaultLeadMinutes: Int = 15,
    val githubRepo: String = "VanBinh2/Doc-chat-zalo",
    val lastUpdateCheckAt: String = "",
    val latestKnownVersion: String = ""
)

/** Quản lý bí mật bằng Android Keystore (EncryptedSharedPreferences) và cài đặt bằng DataStore. */
class SecureStorage(private val context: Context) {

    private object Keys {
        val ONBOARDING = booleanPreferencesKey("onboarding_completed")
        val APP_ENABLED = booleanPreferencesKey("app_enabled")
        val AI_ENABLED = booleanPreferencesKey("ai_enabled")
        val GEMINI_MODEL = stringPreferencesKey("gemini_model")
        val DAILY_LIMIT = intPreferencesKey("daily_ai_limit")
        val GEMINI_LAST_STATUS = stringPreferencesKey("gemini_last_status")
        val GEMINI_LAST_LATENCY = intPreferencesKey("gemini_last_latency_ms")
        val GEMINI_LAST_ERROR = stringPreferencesKey("gemini_last_error")
        val THEME_MODE = stringPreferencesKey("theme_mode")
        val NOTIFY_SOUND = booleanPreferencesKey("notify_sound")
        val NOTIFY_VIBRATE = booleanPreferencesKey("notify_vibrate")
        val SUPPRESS_NATIVE_ZALO = booleanPreferencesKey("suppress_native_zalo_notification")
        val DND_ENABLED = booleanPreferencesKey("dnd_enabled")
        val DND_START = stringPreferencesKey("dnd_start")
        val DND_END = stringPreferencesKey("dnd_end")
        val FB_ENABLED = booleanPreferencesKey("firebase_enabled")
        val FB_AUTO_SYNC = booleanPreferencesKey("firebase_auto_sync")
        val FB_PROJECT = stringPreferencesKey("firebase_project_id")
        val FB_KEY = stringPreferencesKey("firebase_web_api_key")
        val FB_APP_ID = stringPreferencesKey("firebase_app_id")
        val FB_AUTH_DOMAIN = stringPreferencesKey("firebase_auth_domain")
        val FB_EMAIL = stringPreferencesKey("firebase_email")
        val FB_UID = stringPreferencesKey("firebase_uid")
        val FB_LAST_STATUS = stringPreferencesKey("firebase_last_status")
        val LAST_SYNC = stringPreferencesKey("last_sync_at")
        val DEVICE_ID = stringPreferencesKey("device_id")
        val DEVICE_NAME = stringPreferencesKey("device_name")
        val FALLBACK_KWS = stringPreferencesKey("fallback_keywords")
        val V5_MIGRATED = booleanPreferencesKey("v5_migrated")
        // V7.0 keys
        val AI_LEARNING_ENABLED = booleanPreferencesKey("ai_learning_enabled")
        val WEIGHT_BRAND = doublePreferencesKey("weight_brand")
        val WEIGHT_CATEGORY = doublePreferencesKey("weight_category")
        val WEIGHT_PRICE = doublePreferencesKey("weight_price")
        val WEIGHT_FEEDBACK = doublePreferencesKey("weight_feedback")
        val PRICE_DROP_ALERT_PERCENT = intPreferencesKey("price_drop_alert_percent")
        val SECURITY_BLOCK_LINKS = booleanPreferencesKey("security_block_suspicious_links")
        val REMINDER_LEAD_MINS = intPreferencesKey("reminder_default_lead_minutes")
        val GITHUB_REPO = stringPreferencesKey("github_repo")
        val LAST_UPDATE_CHECK = stringPreferencesKey("last_update_check_at")
        val LATEST_KNOWN_VER = stringPreferencesKey("latest_known_version")
    }

    private val encryptedPrefs: SharedPreferences by lazy {
        val masterKey = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        EncryptedSharedPreferences.create(
            context,
            "smart_voucher_keystore_vault",
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
    }

    private fun mapPreferences(p: androidx.datastore.preferences.core.Preferences): AppSettingsState {
        return AppSettingsState(
            onboardingCompleted = p[Keys.ONBOARDING] ?: false,
            appEnabled = p[Keys.APP_ENABLED] ?: true,
            aiEnabled = p[Keys.AI_ENABLED] ?: true,
            geminiModel = p[Keys.GEMINI_MODEL] ?: "gemini-2.5-flash-lite",
            dailyAiLimit = p[Keys.DAILY_LIMIT] ?: 30,
            geminiLastStatus = p[Keys.GEMINI_LAST_STATUS] ?: "not_tested",
            geminiLastLatencyMs = p[Keys.GEMINI_LAST_LATENCY] ?: 0,
            geminiLastError = p[Keys.GEMINI_LAST_ERROR] ?: "",
            themeMode = p[Keys.THEME_MODE] ?: "system",
            notifySound = p[Keys.NOTIFY_SOUND] ?: true,
            notifyVibrate = p[Keys.NOTIFY_VIBRATE] ?: true,
            suppressNativeZaloNotification = p[Keys.SUPPRESS_NATIVE_ZALO] ?: false,
            dndEnabled = p[Keys.DND_ENABLED] ?: false,
            dndStart = p[Keys.DND_START] ?: "23:00",
            dndEnd = p[Keys.DND_END] ?: "07:00",
            firebaseEnabled = p[Keys.FB_ENABLED] ?: false,
            firebaseAutoSync = p[Keys.FB_AUTO_SYNC] ?: true,
            firebaseProjectId = p[Keys.FB_PROJECT] ?: "",
            firebaseWebApiKey = p[Keys.FB_KEY] ?: "",
            firebaseAppId = p[Keys.FB_APP_ID] ?: "",
            firebaseAuthDomain = p[Keys.FB_AUTH_DOMAIN] ?: "",
            firebaseEmail = p[Keys.FB_EMAIL] ?: "",
            firebaseUid = p[Keys.FB_UID] ?: "",
            firebaseLastStatus = p[Keys.FB_LAST_STATUS] ?: "not_tested",
            lastSyncAt = p[Keys.LAST_SYNC] ?: "",
            deviceId = p[Keys.DEVICE_ID] ?: "",
            deviceName = p[Keys.DEVICE_NAME] ?: "${Build.MANUFACTURER} ${Build.MODEL}",
            fallbackKeywords = p[Keys.FALLBACK_KWS] ?: AppSettingsState().fallbackKeywords,
            aiLearningEnabled = p[Keys.AI_LEARNING_ENABLED] ?: true,
            weightBrand = p[Keys.WEIGHT_BRAND] ?: 0.30,
            weightCategory = p[Keys.WEIGHT_CATEGORY] ?: 0.25,
            weightPrice = p[Keys.WEIGHT_PRICE] ?: 0.25,
            weightFeedback = p[Keys.WEIGHT_FEEDBACK] ?: 0.20,
            priceDropAlertPercent = p[Keys.PRICE_DROP_ALERT_PERCENT] ?: 15,
            securityBlockSuspiciousLinks = p[Keys.SECURITY_BLOCK_LINKS] ?: true,
            reminderDefaultLeadMinutes = p[Keys.REMINDER_LEAD_MINS] ?: 15,
            githubRepo = p[Keys.GITHUB_REPO] ?: "VanBinh2/Doc-chat-zalo",
            lastUpdateCheckAt = p[Keys.LAST_UPDATE_CHECK] ?: "",
            latestKnownVersion = p[Keys.LATEST_KNOWN_VER] ?: ""
        )
    }

    val settingsFlow: Flow<AppSettingsState> = context.settingsDataStore.data.map { p -> mapPreferences(p) }

    suspend fun getSettings(): AppSettingsState = settingsFlow.first()

    suspend fun ensureDeviceId(): String {
        val current = getSettings().deviceId
        if (current.isNotBlank()) return current
        val created = "and-${UUID.randomUUID().toString().replace("-", "").take(12)}"
        context.settingsDataStore.edit { it[Keys.DEVICE_ID] = created }
        return created
    }

    suspend fun updateSettings(transform: (AppSettingsState) -> AppSettingsState) {
        context.settingsDataStore.edit { p ->
            val curr = mapPreferences(p)
            val next = transform(curr)
            p[Keys.ONBOARDING] = next.onboardingCompleted
            p[Keys.APP_ENABLED] = next.appEnabled
            p[Keys.AI_ENABLED] = next.aiEnabled
            p[Keys.GEMINI_MODEL] = next.geminiModel
            p[Keys.DAILY_LIMIT] = next.dailyAiLimit.coerceIn(0, 100)
            p[Keys.GEMINI_LAST_STATUS] = next.geminiLastStatus
            p[Keys.GEMINI_LAST_LATENCY] = next.geminiLastLatencyMs
            p[Keys.GEMINI_LAST_ERROR] = next.geminiLastError
            p[Keys.THEME_MODE] = next.themeMode
            p[Keys.NOTIFY_SOUND] = next.notifySound
            p[Keys.NOTIFY_VIBRATE] = next.notifyVibrate
            p[Keys.SUPPRESS_NATIVE_ZALO] = next.suppressNativeZaloNotification
            p[Keys.DND_ENABLED] = next.dndEnabled
            p[Keys.DND_START] = next.dndStart
            p[Keys.DND_END] = next.dndEnd
            p[Keys.FB_ENABLED] = next.firebaseEnabled
            p[Keys.FB_AUTO_SYNC] = next.firebaseAutoSync
            p[Keys.FB_PROJECT] = next.firebaseProjectId
            p[Keys.FB_KEY] = next.firebaseWebApiKey
            p[Keys.FB_APP_ID] = next.firebaseAppId
            p[Keys.FB_AUTH_DOMAIN] = next.firebaseAuthDomain
            p[Keys.FB_EMAIL] = next.firebaseEmail
            p[Keys.FB_UID] = next.firebaseUid
            p[Keys.FB_LAST_STATUS] = next.firebaseLastStatus
            p[Keys.LAST_SYNC] = next.lastSyncAt
            if (next.deviceId.isNotBlank()) p[Keys.DEVICE_ID] = next.deviceId
            p[Keys.DEVICE_NAME] = next.deviceName
            p[Keys.FALLBACK_KWS] = next.fallbackKeywords
            p[Keys.AI_LEARNING_ENABLED] = next.aiLearningEnabled
            p[Keys.WEIGHT_BRAND] = next.weightBrand.coerceIn(0.0, 1.0)
            p[Keys.WEIGHT_CATEGORY] = next.weightCategory.coerceIn(0.0, 1.0)
            p[Keys.WEIGHT_PRICE] = next.weightPrice.coerceIn(0.0, 1.0)
            p[Keys.WEIGHT_FEEDBACK] = next.weightFeedback.coerceIn(0.0, 1.0)
            p[Keys.PRICE_DROP_ALERT_PERCENT] = next.priceDropAlertPercent.coerceIn(1, 90)
            p[Keys.SECURITY_BLOCK_LINKS] = next.securityBlockSuspiciousLinks
            p[Keys.REMINDER_LEAD_MINS] = next.reminderDefaultLeadMinutes.coerceIn(1, 1440)
            p[Keys.GITHUB_REPO] = next.githubRepo.ifBlank { "VanBinh2/Doc-chat-zalo" }
            p[Keys.LAST_UPDATE_CHECK] = next.lastUpdateCheckAt
            p[Keys.LATEST_KNOWN_VER] = next.latestKnownVersion
        }
    }

    fun setSecret(key: String, value: String) {
        if (value.isBlank()) {
            encryptedPrefs.edit().remove(key).apply()
        } else {
            encryptedPrefs.edit().putString(key, value).apply()
        }
    }

    fun getSecret(key: String): String = encryptedPrefs.getString(key, "") ?: ""

    fun hasGeminiKey(): Boolean = getSecret("gemini_api_key").isNotBlank()

    fun hasFirebaseSession(): Boolean =
        getSecret("firebase_refresh_token").isNotBlank() || getSecret("firebase_id_token").isNotBlank()

    fun clearSecrets() {
        encryptedPrefs.edit().clear().apply()
    }

    /** Di trú dữ liệu từ V5 SharedPreferences ("settings") sang Room + Keystore + DataStore (KHÔNG giữ mật khẩu). */
    suspend fun migrateFromV5IfNeeded(db: AppDatabase) {
        // Luôn dọn sạch khóa firebase_password cũ nếu còn tồn đọng
        if (getSecret("firebase_password").isNotBlank()) {
            setSecret("firebase_password", "")
        }

        val prefs = context.settingsDataStore.data.first()
        if (prefs[Keys.V5_MIGRATED] == true) return

        val v5 = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
        val hasV5Data = v5.all.isNotEmpty()
        if (hasV5Data) {
            val now = Instant.now().toString()
            val apiKey = v5.getString("api_key", "") ?: ""
            if (apiKey.isNotBlank()) setSecret("gemini_api_key", apiKey)

            val rawGroups = v5.getString("group", "") ?: ""
            for (line in rawGroups.split("\n")) {
                val trimmed = line.trim()
                if (trimmed.isEmpty()) continue
                val enabled = !trimmed.startsWith("#")
                val body = if (enabled) trimmed else trimmed.substring(1).trim()
                val parts = body.split("|", limit = 2)
                val name = parts[0].trim()
                if (name.isEmpty()) continue
                val customNeeds = if (parts.size > 1) parts[1].trim() else ""
                db.groupDao().upsert(
                    ZaloGroupEntity(
                        id = "grp-${UUID.randomUUID().toString().take(10)}",
                        zaloName = name,
                        displayName = name,
                        enabled = enabled,
                        useGlobalPreferences = customNeeds.isEmpty(),
                        customNeeds = customNeeds,
                        createdAt = now,
                        updatedAt = now
                    )
                )
            }

            val v5Needs = v5.getString("needs", "") ?: ""
            if (v5Needs.isNotBlank()) {
                for (pref in TextAndFilterEngine.parseNaturalPreference(v5Needs)) {
                    db.preferenceDao().upsert(pref)
                }
            }

            updateSettings { s ->
                s.copy(
                    geminiModel = v5.getString("model", s.geminiModel) ?: s.geminiModel,
                    firebaseProjectId = v5.getString("firebase_project", "") ?: "",
                    firebaseWebApiKey = v5.getString("firebase_key", "") ?: "",
                    firebaseEmail = v5.getString("firebase_email", "") ?: "",
                    firebaseEnabled = !(v5.getString("firebase_project", "").isNullOrBlank()),
                    fallbackKeywords = v5.getString("keys", s.fallbackKeywords) ?: s.fallbackKeywords
                )
            }

            // Xóa khóa bí mật dạng plain-text khỏi SharedPreferences V5 cũ sau khi chuyển sang Keystore
            v5.edit().remove("api_key").remove("firebase_password").apply()
        }
        context.settingsDataStore.edit { it[Keys.V5_MIGRATED] = true }
    }
}
