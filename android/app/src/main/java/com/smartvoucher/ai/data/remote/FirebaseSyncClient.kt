package com.smartvoucher.ai.data.remote

import android.os.Build
import com.smartvoucher.ai.data.local.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.FormBody
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.time.Instant
import java.util.concurrent.TimeUnit

data class FirestoreProbeResult(
    val ok: Boolean,
    val category: String,
    val message: String,
    val latencyMs: Int = 0
)

class FirebaseCategoryException(val category: String, message: String) : IllegalStateException(message)

/** Khách hàng Firebase Auth + Firestore REST API V7.0 (Spark Free Plan), KHÔNG lưu mật khẩu sau đăng nhập, hỗ trợ Tombstone sync. */
class FirebaseSyncClient(
    private val db: AppDatabase,
    private val storage: SecureStorage
) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(18, TimeUnit.SECONDS)
        .build()

    private val jsonMedia = "application/json; charset=utf-8".toMediaType()
    private var cachedIdToken: String = ""
    private var tokenExpiresAtMs: Long = 0L

    companion object {
        const val MAX_QUEUE_RETRIES = 5
    }

    private fun mapAuthOrHttpError(httpCode: Int, rawErr: String): Pair<String, String> {
        val u = rawErr.uppercase()
        return when {
            "INVALID_LOGIN_CREDENTIALS" in u -> "AUTH_ERROR" to "Email hoặc mật khẩu không đúng."
            "INVALID_PASSWORD" in u -> "AUTH_ERROR" to "Mật khẩu không đúng."
            "EMAIL_NOT_FOUND" in u -> "AUTH_ERROR" to "Email chưa được đăng ký trên dự án Firebase này."
            "USER_DISABLED" in u -> "AUTH_ERROR" to "Tài khoản này đã bị vô hiệu hóa."
            "EMAIL_EXISTS" in u -> "AUTH_ERROR" to "Email đã tồn tại. Vui lòng chọn Đăng nhập."
            "WEAK_PASSWORD" in u -> "AUTH_ERROR" to "Mật khẩu phải có ít nhất 6 ký tự."
            "OPERATION_NOT_ALLOWED" in u -> "AUTH_ERROR" to "Chưa bật Email/Password trong Firebase Authentication."
            "API_KEY_INVALID" in u -> "CONFIG_ERROR" to "Firebase Web API Key không hợp lệ."
            httpCode == 403 && "PERMISSION_DENIED" in u -> "RULES_ERROR" to "Firestore Security Rules từ chối truy cập (PERMISSION_DENIED)."
            httpCode == 401 || "UNAUTHENTICATED" in u -> "AUTH_ERROR" to "Phiên đăng nhập Firebase không hợp lệ hoặc đã hết hạn."
            httpCode == 404 -> "NOT_FOUND" to "Không tìm thấy Cloud Firestore cho Project ID này."
            else -> "FIREBASE_ERROR" to "Firebase HTTP $httpCode: $rawErr"
        }
    }

    private fun httpJson(
        url: String,
        body: JSONObject? = null,
        method: String = "GET",
        bearer: String? = null
    ): JSONObject {
        val builder = Request.Builder().url(url)
        if (!bearer.isNullOrBlank()) builder.addHeader("Authorization", "Bearer $bearer")
        when (method) {
            "GET" -> builder.get()
            "DELETE" -> builder.delete()
            else -> builder.method(method, (body?.toString() ?: "{}").toRequestBody(jsonMedia))
        }
        try {
            client.newCall(builder.build()).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    val errMsg = try {
                        JSONObject(raw).optJSONObject("error")?.optString("message") ?: "HTTP ${resp.code}"
                    } catch (_: Exception) {
                        "HTTP ${resp.code}"
                    }
                    val (cat, friendly) = mapAuthOrHttpError(resp.code, errMsg)
                    throw FirebaseCategoryException(cat, friendly)
                }
                return if (raw.isBlank()) JSONObject() else JSONObject(raw)
            }
        } catch (e: FirebaseCategoryException) {
            throw e
        } catch (e: Exception) {
            throw FirebaseCategoryException("NETWORK_ERROR", "Mất kết nối mạng tới Firebase: ${e.message}")
        }
    }

    fun validateConfig(
        projectId: String,
        webKey: String,
        appId: String = "",
        authDomain: String = ""
    ): Pair<Boolean, String> {
        val pid = projectId.trim()
        val key = webKey.trim()
        if (pid.isBlank()) return false to "Thiếu Firebase Project ID."
        if (!pid.matches(Regex("[a-z0-9-]+"))) return false to "Project ID chỉ gồm chữ thường a-z, số 0-9 và dấu '-'."
        if (key.length < 20) return false to "Firebase Web API Key chưa hợp lệ."
        if (appId.isNotBlank() && ":" !in appId) return false to "Firebase App ID không đúng định dạng."
        if (authDomain.isNotBlank() && "." !in authDomain) return false to "Auth Domain không đúng định dạng."
        return true to "Cấu hình Firebase hợp lệ cho dự án '$pid'."
    }

    suspend fun signIn(email: String, password: String): JSONObject = withContext(Dispatchers.IO) {
        val s = storage.getSettings()
        val key = s.firebaseWebApiKey.trim()
        if (key.isBlank()) throw FirebaseCategoryException("CONFIG_ERROR", "Chưa cấu hình Firebase Web API Key.")
        val resp = httpJson(
            "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=$key",
            JSONObject().put("email", email.trim()).put("password", password).put("returnSecureToken", true),
            "POST"
        )
        storeSession(email.trim(), resp)
        resp
    }

    suspend fun signUp(email: String, password: String): JSONObject = withContext(Dispatchers.IO) {
        val s = storage.getSettings()
        val key = s.firebaseWebApiKey.trim()
        if (key.isBlank()) throw FirebaseCategoryException("CONFIG_ERROR", "Chưa cấu hình Firebase Web API Key.")
        val resp = httpJson(
            "https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=$key",
            JSONObject().put("email", email.trim()).put("password", password).put("returnSecureToken", true),
            "POST"
        )
        storeSession(email.trim(), resp)
        resp
    }

    suspend fun sendPasswordReset(email: String) = withContext(Dispatchers.IO) {
        val key = storage.getSettings().firebaseWebApiKey.trim()
        if (key.isBlank()) throw FirebaseCategoryException("CONFIG_ERROR", "Chưa cấu hình Firebase Web API Key.")
        httpJson(
            "https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key=$key",
            JSONObject().put("requestType", "PASSWORD_RESET").put("email", email.trim()),
            "POST"
        )
    }

    suspend fun signOut() {
        cachedIdToken = ""
        tokenExpiresAtMs = 0L
        storage.setSecret("firebase_password", "")
        storage.setSecret("firebase_refresh_token", "")
        storage.setSecret("firebase_id_token", "")
        storage.updateSettings { it.copy(firebaseUid = "", firebaseEnabled = false, firebaseLastStatus = "signed_out") }
    }

    suspend fun clearLocalConfig() {
        signOut()
        storage.updateSettings {
            it.copy(
                firebaseProjectId = "",
                firebaseWebApiKey = "",
                firebaseAppId = "",
                firebaseAuthDomain = "",
                firebaseEmail = "",
                lastSyncAt = "",
                firebaseLastStatus = "not_configured"
            )
        }
    }

    private suspend fun storeSession(email: String, resp: JSONObject) {
        val uid = resp.optString("localId")
        val idToken = resp.optString("idToken")
        val refresh = resp.optString("refreshToken")
        val expiresIn = resp.optLong("expiresIn", 3600L)
        cachedIdToken = idToken
        tokenExpiresAtMs = System.currentTimeMillis() + maxOf(60L, expiresIn - 120L) * 1000L
        storage.setSecret("firebase_password", "")
        if (refresh.isNotBlank()) storage.setSecret("firebase_refresh_token", refresh)
        if (idToken.isNotBlank()) storage.setSecret("firebase_id_token", idToken)
        storage.updateSettings {
            it.copy(firebaseEmail = email, firebaseUid = uid, firebaseEnabled = true, firebaseLastStatus = "signed_in")
        }
    }

    private suspend fun ensureSession(): Triple<String, String, String> {
        val s = storage.getSettings()
        val project = s.firebaseProjectId.trim()
        val key = s.firebaseWebApiKey.trim()
        val (cfgOk, cfgMsg) = validateConfig(project, key, s.firebaseAppId, s.firebaseAuthDomain)
        if (!cfgOk) throw FirebaseCategoryException("CONFIG_ERROR", cfgMsg)

        if (cachedIdToken.isNotBlank() && System.currentTimeMillis() < tokenExpiresAtMs && s.firebaseUid.isNotBlank()) {
            return Triple(project, s.firebaseUid, cachedIdToken)
        }

        val refreshToken = storage.getSecret("firebase_refresh_token")
        if (refreshToken.isBlank()) {
            throw FirebaseCategoryException("AUTH_ERROR", "Chưa đăng nhập Firebase hoặc phiên đã đăng xuất. Vui lòng đăng nhập lại.")
        }

        try {
            val form = FormBody.Builder()
                .add("grant_type", "refresh_token")
                .add("refresh_token", refreshToken)
                .build()
            val req = Request.Builder().url("https://securetoken.googleapis.com/v1/token?key=$key").post(form).build()
            client.newCall(req).execute().use { resp ->
                if (resp.isSuccessful) {
                    val tok = JSONObject(resp.body?.string().orEmpty())
                    cachedIdToken = tok.getString("id_token")
                    tokenExpiresAtMs = System.currentTimeMillis() + maxOf(60L, tok.optLong("expires_in", 3600L) - 120L) * 1000L
                    val uid = tok.optString("user_id", s.firebaseUid)
                    val nextRef = tok.optString("refresh_token")
                    if (nextRef.isNotBlank()) storage.setSecret("firebase_refresh_token", nextRef)
                    storage.setSecret("firebase_id_token", cachedIdToken)
                    storage.updateSettings { it.copy(firebaseUid = uid, firebaseEnabled = true) }
                    return Triple(project, uid, cachedIdToken)
                }
            }
        } catch (e: Exception) {
            throw FirebaseCategoryException("NETWORK_ERROR", "Không làm mới được phiên Firebase (kiểm tra mạng): ${e.message}")
        }

        throw FirebaseCategoryException("AUTH_ERROR", "Phiên Firebase đã hết hạn. Vui lòng đăng nhập lại.")
    }

    suspend fun testFirestoreConnection(): FirestoreProbeResult = withContext(Dispatchers.IO) {
        val t0 = System.currentTimeMillis()
        val s = storage.getSettings()
        val (cfgOk, cfgMsg) = validateConfig(s.firebaseProjectId, s.firebaseWebApiKey, s.firebaseAppId, s.firebaseAuthDomain)
        if (!cfgOk) {
            storage.updateSettings { it.copy(firebaseLastStatus = "config_error") }
            return@withContext FirestoreProbeResult(false, "CONFIG_ERROR", cfgMsg, 0)
        }
        try {
            val (project, uid, token) = ensureSession()
            val base = "https://firestore.googleapis.com/v1/projects/$project/databases/(default)/documents/users/$uid"
            val probeUrl = "$base/devices/_conn_test"
            val probeDoc = mapToDoc(
                mapOf(
                    "deviceId" to "_conn_test",
                    "deviceName" to "AndroidProbe",
                    "platform" to "Android",
                    "appVersion" to "7.0.1",
                    "lastSeenAt" to Instant.now().toString()
                )
            )
            httpJson(probeUrl, probeDoc, "PATCH", token)
            val readDoc = httpJson(probeUrl, null, "GET", token)
            val readMap = docToMap(readDoc)
            if (readMap["deviceId"]?.toString() != "_conn_test") {
                throw FirebaseCategoryException("FIRESTORE_ERROR", "Dữ liệu đọc lại từ Firestore không khớp.")
            }
            httpJson(probeUrl, null, "DELETE", token)
            val lat = (System.currentTimeMillis() - t0).toInt()
            storage.updateSettings { it.copy(firebaseLastStatus = "firestore_ok") }
            FirestoreProbeResult(true, "OK", "Kết nối Firestore thành công ($lat ms; ghi/đọc/xóa đạt).", lat)
        } catch (e: FirebaseCategoryException) {
            val lat = (System.currentTimeMillis() - t0).toInt()
            storage.updateSettings { it.copy(firebaseLastStatus = e.category.lowercase()) }
            FirestoreProbeResult(false, e.category, e.message ?: "Lỗi Firestore", lat)
        } catch (e: Exception) {
            val lat = (System.currentTimeMillis() - t0).toInt()
            storage.updateSettings { it.copy(firebaseLastStatus = "error") }
            FirestoreProbeResult(false, "NETWORK_ERROR", e.message ?: "Lỗi kết nối Firestore", lat)
        }
    }

    private fun toFirestoreVal(v: Any?): JSONObject {
        if (v == null || v === JSONObject.NULL) return JSONObject().put("nullValue", JSONObject.NULL)
        return when (v) {
            is Boolean -> JSONObject().put("booleanValue", v)
            is Int -> JSONObject().put("integerValue", v.toString())
            is Long -> JSONObject().put("integerValue", v.toString())
            is Double -> JSONObject().put("doubleValue", v)
            is JSONArray -> {
                val arr = JSONArray()
                for (i in 0 until v.length()) arr.put(toFirestoreVal(v.opt(i)))
                JSONObject().put("arrayValue", JSONObject().put("values", arr))
            }
            else -> JSONObject().put("stringValue", v.toString())
        }
    }

    private fun fromFirestoreVal(node: JSONObject): Any? {
        return when {
            node.has("nullValue") -> null
            node.has("booleanValue") -> node.getBoolean("booleanValue")
            node.has("integerValue") -> node.getString("integerValue").toLongOrNull() ?: 0L
            node.has("doubleValue") -> node.getDouble("doubleValue")
            node.has("stringValue") -> node.getString("stringValue")
            node.has("arrayValue") -> {
                val vals = node.getJSONObject("arrayValue").optJSONArray("values") ?: JSONArray()
                JSONArray().apply { for (i in 0 until vals.length()) put(fromFirestoreVal(vals.getJSONObject(i))) }
            }
            else -> null
        }
    }

    private fun mapToDoc(map: Map<String, Any?>): JSONObject {
        val fields = JSONObject()
        for ((k, v) in map) fields.put(k, toFirestoreVal(v))
        return JSONObject().put("fields", fields)
    }

    private fun docToMap(doc: JSONObject): Map<String, Any?> {
        val fields = doc.optJSONObject("fields") ?: return emptyMap()
        val out = mutableMapOf<String, Any?>()
        val keys = fields.keys()
        while (keys.hasNext()) {
            val k = keys.next()
            out[k] = fromFirestoreVal(fields.getJSONObject(k))
        }
        return out
    }

    private fun listCollection(colUrl: String, token: String): List<Pair<String, Map<String, Any?>>> {
        val result = mutableListOf<Pair<String, Map<String, Any?>>>()
        var pageToken = ""
        while (true) {
            val url = "$colUrl?pageSize=100" + if (pageToken.isNotBlank()) "&pageToken=${URLEncoder.encode(pageToken, "UTF-8")}" else ""
            val resp = try {
                httpJson(url, null, "GET", token)
            } catch (_: Exception) {
                break
            }
            val docs = resp.optJSONArray("documents") ?: JSONArray()
            for (i in 0 until docs.length()) {
                val d = docs.getJSONObject(i)
                val docId = d.optString("name").substringAfterLast('/')
                result.add(docId to docToMap(d))
            }
            pageToken = resp.optString("nextPageToken")
            if (pageToken.isBlank()) break
        }
        return result
    }

    suspend fun flushQueue(): Pair<Int, Int> = withContext(Dispatchers.IO) {
        val pending = db.syncQueueDao().getPending(50, MAX_QUEUE_RETRIES)
        if (pending.isEmpty()) return@withContext 0 to 0
        val (project, uid, token) = ensureSession()
        val base = "https://firestore.googleapis.com/v1/projects/$project/databases/(default)/documents/users/$uid"
        var ok = 0
        var fail = 0
        for (item in pending) {
            try {
                val url = "$base/${item.entityType}/${item.entityId}"
                if (item.operation == "DELETE") {
                    runCatching { httpJson(url, null, "DELETE", token) }
                } else {
                    val obj = JSONObject(item.payloadJson)
                    val map = mutableMapOf<String, Any?>()
                    val ks = obj.keys()
                    while (ks.hasNext()) {
                        val k = ks.next()
                        map[k] = obj.opt(k)
                    }
                    httpJson(url, mapToDoc(map), "PATCH", token)
                }
                db.syncQueueDao().deleteById(item.id)
                ok++
            } catch (e: Exception) {
                db.syncQueueDao().markAttemptFailed(item.id, (e.message ?: "sync_error").take(240), Instant.now().toString())
                fail++
            }
        }
        ok to fail
    }

    private suspend fun syncTombstones(base: String, token: String) {
        val remoteTombstones = listCollection("$base/tombstones", token).toMap()
        val localTombstones = db.tombstoneDao().getAll().associateBy { "${it.entityType}__${it.entityId}" }

        for ((docId, t) in localTombstones) {
            if (docId !in remoteTombstones) {
                runCatching {
                    httpJson(
                        "$base/tombstones/$docId",
                        mapToDoc(
                            mapOf(
                                "entity_type" to t.entityType,
                                "entity_id" to t.entityId,
                                "deleted_at" to t.deletedAt,
                                "deleted" to true
                            )
                        ),
                        "PATCH",
                        token
                    )
                }
                runCatching { httpJson("$base/${t.entityType}/${t.entityId}", null, "DELETE", token) }
            }
        }

        for ((_, rt) in remoteTombstones) {
            val eType = rt["entity_type"]?.toString().orEmpty()
            val eId = rt["entity_id"]?.toString().orEmpty()
            val dAt = rt["deleted_at"]?.toString().orEmpty().ifBlank { Instant.now().toString() }
            if (eType.isBlank() || eId.isBlank()) continue
            db.tombstoneDao().upsert(TombstoneEntity("${eType}__${eId}", eType, eId, dAt))
            when (eType) {
                "groups" -> db.groupDao().deleteById(eId)
                "preferences" -> db.preferenceDao().deleteById(eId)
                "vouchers" -> {
                    val v = db.voucherDao().findByHash(eId)
                    if (v != null) db.voucherDao().deleteById(v.id) else db.voucherDao().deleteById(eId)
                }
                "favorites" -> {
                    val v = db.voucherDao().findByHash(eId)
                    if (v != null) db.voucherDao().removeFavorite(v.id)
                }
                "wishlist" -> db.wishlistDao().deleteById(eId)
                "reminders" -> db.reminderDao().deleteById(eId)
                "budgets" -> db.budgetDao().deleteById(eId)
            }
        }
    }

    suspend fun syncAll(): String = withContext(Dispatchers.IO) {
        val (project, uid, token) = ensureSession()
        val base = "https://firestore.googleapis.com/v1/projects/$project/databases/(default)/documents/users/$uid"
        val devId = storage.ensureDeviceId()
        val now = Instant.now().toString()
        val settings = storage.getSettings()

        // 1. Đăng ký thiết bị hiện tại
        httpJson(
            "$base/devices/$devId",
            mapToDoc(
                mapOf(
                    "deviceId" to devId,
                    "deviceName" to settings.deviceName.ifBlank { "${Build.MANUFACTURER} ${Build.MODEL}" },
                    "platform" to "Android",
                    "appVersion" to "7.0.1",
                    "lastSeenAt" to now
                )
            ),
            "PATCH",
            token
        )

        // 2. Xả hàng đợi Offline trước & đồng bộ Tombstone 2 chiều
        flushQueue()
        syncTombstones(base, token)

        // 3. Đồng bộ nhóm Zalo (Last-write-wins theo updated_at + tôn trọng tombstone)
        val remoteGroups = listCollection("$base/groups", token).toMap()
        val localGroups = db.groupDao().getAll().associateBy { it.id }
        for ((gid, g) in localGroups) {
            if (db.tombstoneDao().exists("groups", gid)) continue
            val rg = remoteGroups[gid]
            val rUpdated = rg?.get("updated_at")?.toString().orEmpty()
            if (rg == null || g.updatedAt >= rUpdated) {
                httpJson(
                    "$base/groups/$gid",
                    mapToDoc(
                        mapOf(
                            "id" to g.id,
                            "zalo_name" to g.zaloName,
                            "display_name" to g.displayName,
                            "enabled" to g.enabled,
                            "use_global_preferences" to g.useGlobalPreferences,
                            "custom_needs" to g.customNeeds,
                            "priority_level" to g.priorityLevel,
                            "created_at" to g.createdAt,
                            "updated_at" to g.updatedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((gid, rg) in remoteGroups) {
            if (db.tombstoneDao().exists("groups", gid)) continue
            val lg = localGroups[gid]
            val rUpdated = rg["updated_at"]?.toString().orEmpty()
            if (lg == null || rUpdated > lg.updatedAt) {
                db.groupDao().upsert(
                    ZaloGroupEntity(
                        id = gid,
                        zaloName = rg["zalo_name"]?.toString().orEmpty(),
                        displayName = rg["display_name"]?.toString().orEmpty().ifBlank { rg["zalo_name"]?.toString().orEmpty() },
                        enabled = (rg["enabled"] as? Boolean) ?: true,
                        useGlobalPreferences = (rg["use_global_preferences"] as? Boolean) ?: true,
                        customNeeds = rg["custom_needs"]?.toString().orEmpty(),
                        priorityLevel = rg["priority_level"]?.toString().orEmpty().ifBlank { "MEDIUM" },
                        createdAt = rg["created_at"]?.toString().orEmpty().ifBlank { now },
                        updatedAt = rUpdated.ifBlank { now }
                    )
                )
            }
        }

        // 3b. Đồng bộ nhu cầu mua sắm
        val remotePrefs = listCollection("$base/preferences", token).toMap()
        val localPrefs = db.preferenceDao().getAll().associateBy { it.id }
        for ((pid, p) in localPrefs) {
            if (db.tombstoneDao().exists("preferences", pid)) continue
            val rp = remotePrefs[pid]
            val rUpdated = rp?.get("updated_at")?.toString().orEmpty()
            if (rp == null || p.updatedAt >= rUpdated) {
                httpJson(
                    "$base/preferences/$pid",
                    mapToDoc(
                        mapOf(
                            "id" to p.id,
                            "name" to p.name,
                            "natural_text" to p.naturalText,
                            "product_name" to p.productName,
                            "category" to p.category,
                            "brand" to p.brand,
                            "min_price" to p.minPrice,
                            "max_price" to p.maxPrice,
                            "min_discount_percent" to p.minDiscountPercent,
                            "platform" to p.platform,
                            "priority_level" to p.priorityLevel,
                            "enabled" to p.enabled,
                            "created_at" to p.createdAt,
                            "updated_at" to p.updatedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((pid, rp) in remotePrefs) {
            if (db.tombstoneDao().exists("preferences", pid)) continue
            val lp = localPrefs[pid]
            val rUpdated = rp["updated_at"]?.toString().orEmpty()
            if (lp == null || rUpdated > lp.updatedAt) {
                db.preferenceDao().upsert(
                    ShoppingPreferenceEntity(
                        id = pid,
                        name = rp["name"]?.toString().orEmpty().ifBlank { "Nhu cầu đồng bộ" },
                        naturalText = rp["natural_text"]?.toString().orEmpty(),
                        productName = rp["product_name"]?.toString().orEmpty(),
                        category = rp["category"]?.toString().orEmpty().ifBlank { "Khác" },
                        brand = rp["brand"]?.toString().orEmpty(),
                        minPrice = (rp["min_price"] as? Number)?.toLong(),
                        maxPrice = (rp["max_price"] as? Number)?.toLong(),
                        minDiscountPercent = (rp["min_discount_percent"] as? Number)?.toInt(),
                        platform = rp["platform"]?.toString().orEmpty(),
                        priorityLevel = rp["priority_level"]?.toString().orEmpty().ifBlank { "MEDIUM" },
                        enabled = (rp["enabled"] as? Boolean) ?: true,
                        createdAt = rp["created_at"]?.toString().orEmpty().ifBlank { now },
                        updatedAt = rUpdated.ifBlank { now }
                    )
                )
            }
        }

        // 4. Đồng bộ voucher & yêu thích
        val localVouchers = db.voucherDao().getRecent(200)
        val localByHash = localVouchers.associateBy { it.contentHash }
        val remoteVouchers = listCollection("$base/vouchers", token).toMap()
        val remoteFavs = listCollection("$base/favorites", token).toMap()
        for ((vhash, v) in localByHash) {
            if (db.tombstoneDao().exists("vouchers", vhash)) continue
            if (vhash !in remoteVouchers) {
                httpJson(
                    "$base/vouchers/$vhash",
                    mapToDoc(
                        mapOf(
                            "id" to v.id,
                            "product_name" to v.productName,
                            "category" to v.category,
                            "brand" to v.brand,
                            "original_price" to v.originalPrice,
                            "sale_price" to v.salePrice,
                            "discount_percent" to v.discountPercent,
                            "voucher_code" to v.voucherCode,
                            "platform" to v.platform,
                            "product_url" to v.productUrl,
                            "received_at" to v.receivedAt,
                            "source_group_id" to v.sourceGroupId,
                            "source_group_name" to v.sourceGroupName,
                            "match_score" to v.matchScore,
                            "analysis_method" to v.analysisMethod,
                            "confidence" to v.confidence,
                            "reason" to v.reason,
                            "raw_message" to v.rawMessage,
                            "content_hash" to v.contentHash,
                            "updated_at" to v.updatedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((vhash, rv) in remoteVouchers) {
            if (db.tombstoneDao().exists("vouchers", vhash)) continue
            if (vhash !in localByHash) {
                db.voucherDao().upsert(
                    VoucherEntity(
                        id = rv["id"]?.toString() ?: "vch-${vhash.take(10)}",
                        productName = rv["product_name"]?.toString() ?: "Voucher đồng bộ",
                        category = rv["category"]?.toString() ?: "Khác",
                        brand = rv["brand"]?.toString(),
                        originalPrice = (rv["original_price"] as? Number)?.toLong(),
                        salePrice = (rv["sale_price"] as? Number)?.toLong(),
                        discountPercent = (rv["discount_percent"] as? Number)?.toInt(),
                        voucherCode = rv["voucher_code"]?.toString(),
                        platform = rv["platform"]?.toString(),
                        productUrl = rv["product_url"]?.toString(),
                        receivedAt = rv["received_at"]?.toString() ?: now,
                        expiryDate = rv["expiry_date"]?.toString(),
                        sourceGroupId = rv["source_group_id"]?.toString().orEmpty(),
                        sourceGroupName = rv["source_group_name"]?.toString().orEmpty(),
                        matchScore = (rv["match_score"] as? Number)?.toDouble() ?: 0.5,
                        analysisMethod = rv["analysis_method"]?.toString() ?: "SYNC",
                        confidence = (rv["confidence"] as? Number)?.toDouble() ?: 0.5,
                        reason = rv["reason"]?.toString() ?: "Đồng bộ từ thiết bị khác",
                        rawMessage = rv["raw_message"]?.toString().orEmpty(),
                        contentHash = vhash,
                        updatedAt = rv["updated_at"]?.toString() ?: now
                    )
                )
            }
        }
        for ((vhash, _) in remoteFavs) {
            if (db.tombstoneDao().exists("favorites", vhash)) continue
            val localV = db.voucherDao().findByHash(vhash)
            if (localV != null && !db.voucherDao().isFavorite(localV.id)) {
                db.voucherDao().addFavorite(FavoriteEntity(localV.id, now))
            }
        }
        for (v in localVouchers) {
            if (v.contentHash.isNotBlank() &&
                !db.tombstoneDao().exists("favorites", v.contentHash) &&
                db.voucherDao().isFavorite(v.id) &&
                v.contentHash !in remoteFavs
            ) {
                httpJson(
                    "$base/favorites/${v.contentHash}",
                    mapToDoc(mapOf("voucherHash" to v.contentHash, "productName" to v.productName, "updatedAt" to v.updatedAt)),
                    "PATCH",
                    token
                )
            }
        }

        // 5. Đồng bộ V7.0: Wishlist, Price History, Reminders, Budgets
        val remoteWishlist = listCollection("$base/wishlist", token).toMap()
        val localWishlist = db.wishlistDao().getAll().associateBy { it.id }
        for ((wid, w) in localWishlist) {
            if (db.tombstoneDao().exists("wishlist", wid)) continue
            val rw = remoteWishlist[wid]
            val rUp = rw?.get("updated_at")?.toString().orEmpty()
            if (rw == null || w.updatedAt >= rUp) {
                httpJson(
                    "$base/wishlist/$wid",
                    mapToDoc(
                        mapOf(
                            "id" to w.id,
                            "product_name" to w.productName,
                            "canonical_key" to w.canonicalKey,
                            "brand" to w.brand,
                            "category" to w.category,
                            "target_price" to w.targetPrice,
                            "max_price" to w.maxPrice,
                            "preferred_platform" to w.preferredPlatform,
                            "notes" to w.notes,
                            "notify_on_drop" to w.notifyOnDrop,
                            "created_at" to w.createdAt,
                            "updated_at" to w.updatedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((wid, rw) in remoteWishlist) {
            if (db.tombstoneDao().exists("wishlist", wid)) continue
            val lw = localWishlist[wid]
            val rUp = rw["updated_at"]?.toString().orEmpty()
            if (lw == null || rUp > lw.updatedAt) {
                db.wishlistDao().upsert(
                    WishlistItemEntity(
                        id = wid,
                        productName = rw["product_name"]?.toString().orEmpty().ifBlank { "Sản phẩm Wishlist" },
                        canonicalKey = rw["canonical_key"]?.toString().orEmpty(),
                        brand = rw["brand"]?.toString(),
                        category = rw["category"]?.toString().orEmpty().ifBlank { "Khác" },
                        targetPrice = (rw["target_price"] as? Number)?.toLong(),
                        maxPrice = (rw["max_price"] as? Number)?.toLong(),
                        preferredPlatform = rw["preferred_platform"]?.toString(),
                        notes = rw["notes"]?.toString().orEmpty(),
                        notifyOnDrop = (rw["notify_on_drop"] as? Boolean) ?: true,
                        createdAt = rw["created_at"]?.toString().orEmpty().ifBlank { now },
                        updatedAt = rUp.ifBlank { now }
                    )
                )
            }
        }

        val remotePrices = listCollection("$base/price_history", token).toMap()
        val localPrices = db.priceHistoryDao().getRecent(200).associateBy { it.id }
        for ((pid, p) in localPrices) {
            if (pid !in remotePrices && p.salePrice > 0) {
                httpJson(
                    "$base/price_history/$pid",
                    mapToDoc(
                        mapOf(
                            "id" to p.id,
                            "canonical_key" to p.canonicalKey,
                            "product_name" to p.productName,
                            "brand" to p.brand,
                            "variant" to p.variant,
                            "category" to p.category,
                            "platform" to p.platform,
                            "original_price" to p.originalPrice,
                            "sale_price" to p.salePrice,
                            "discount_percent" to p.discountPercent,
                            "voucher_code" to p.voucherCode,
                            "recorded_at" to p.recordedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((pid, rp) in remotePrices) {
            val sp = (rp["sale_price"] as? Number)?.toLong() ?: 0L
            if (pid !in localPrices && sp > 0L) {
                db.priceHistoryDao().upsert(
                    PriceHistoryEntity(
                        id = pid,
                        canonicalKey = rp["canonical_key"]?.toString().orEmpty(),
                        productName = rp["product_name"]?.toString().orEmpty().ifBlank { "Sản phẩm" },
                        brand = rp["brand"]?.toString(),
                        variant = rp["variant"]?.toString(),
                        category = rp["category"]?.toString().orEmpty().ifBlank { "Khác" },
                        platform = rp["platform"]?.toString(),
                        originalPrice = (rp["original_price"] as? Number)?.toLong(),
                        salePrice = sp,
                        discountPercent = (rp["discount_percent"] as? Number)?.toInt(),
                        voucherCode = rp["voucher_code"]?.toString(),
                        sourceVoucherId = rp["source_voucher_id"]?.toString(),
                        recordedAt = rp["recorded_at"]?.toString().orEmpty().ifBlank { now }
                    )
                )
            }
        }

        val remoteReminders = listCollection("$base/reminders", token).toMap()
        val localReminders = db.reminderDao().getAll().associateBy { it.id }
        for ((rid, r) in localReminders) {
            if (db.tombstoneDao().exists("reminders", rid)) continue
            val rr = remoteReminders[rid]
            val rUp = rr?.get("updated_at")?.toString().orEmpty()
            if (rr == null || r.updatedAt >= rUp) {
                httpJson(
                    "$base/reminders/$rid",
                    mapToDoc(
                        mapOf(
                            "id" to r.id,
                            "voucher_id" to r.voucherId,
                            "title" to r.title,
                            "message" to r.message,
                            "trigger_at" to r.triggerAt,
                            "lead_minutes" to r.leadMinutes,
                            "repeat_rule" to r.repeatRule,
                            "status" to r.status,
                            "notification_key" to r.notificationKey,
                            "created_at" to r.createdAt,
                            "updated_at" to r.updatedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((rid, rr) in remoteReminders) {
            if (db.tombstoneDao().exists("reminders", rid)) continue
            val lr = localReminders[rid]
            val rUp = rr["updated_at"]?.toString().orEmpty()
            if (lr == null || rUp > lr.updatedAt) {
                db.reminderDao().upsert(
                    ReminderEntity(
                        id = rid,
                        voucherId = rr["voucher_id"]?.toString(),
                        title = rr["title"]?.toString().orEmpty().ifBlank { "Nhắc nhở Flash Sale" },
                        message = rr["message"]?.toString().orEmpty(),
                        triggerAt = rr["trigger_at"]?.toString().orEmpty().ifBlank { now },
                        leadMinutes = (rr["lead_minutes"] as? Number)?.toInt() ?: 15,
                        repeatRule = rr["repeat_rule"]?.toString().orEmpty().ifBlank { "ONCE" },
                        status = rr["status"]?.toString().orEmpty().ifBlank { "PENDING" },
                        notificationKey = rr["notification_key"]?.toString().orEmpty().ifBlank { "rem-$rid" },
                        createdAt = rr["created_at"]?.toString().orEmpty().ifBlank { now },
                        updatedAt = rUp.ifBlank { now }
                    )
                )
            }
        }

        val remoteBudgets = listCollection("$base/budgets", token).toMap()
        val localBudgets = db.budgetDao().getAll().associateBy { it.id }
        for ((bid, b) in localBudgets) {
            if (db.tombstoneDao().exists("budgets", bid)) continue
            val rb = remoteBudgets[bid]
            val rUp = rb?.get("updated_at")?.toString().orEmpty()
            if (rb == null || b.updatedAt >= rUp) {
                httpJson(
                    "$base/budgets/$bid",
                    mapToDoc(
                        mapOf(
                            "id" to b.id,
                            "category" to b.category,
                            "period_month" to b.periodMonth,
                            "monthly_limit" to b.monthlyLimit,
                            "spent_estimate" to b.spentEstimate,
                            "alert_threshold_percent" to b.alertThresholdPercent,
                            "updated_at" to b.updatedAt
                        )
                    ),
                    "PATCH",
                    token
                )
            }
        }
        for ((bid, rb) in remoteBudgets) {
            if (db.tombstoneDao().exists("budgets", bid)) continue
            val lb = localBudgets[bid]
            val rUp = rb["updated_at"]?.toString().orEmpty()
            if (lb == null || rUp > lb.updatedAt) {
                db.budgetDao().upsert(
                    BudgetEntity(
                        id = bid,
                        category = rb["category"]?.toString().orEmpty().ifBlank { "Tổng hợp" },
                        periodMonth = rb["period_month"]?.toString().orEmpty(),
                        monthlyLimit = (rb["monthly_limit"] as? Number)?.toLong() ?: 0L,
                        spentEstimate = (rb["spent_estimate"] as? Number)?.toLong() ?: 0L,
                        alertThresholdPercent = (rb["alert_threshold_percent"] as? Number)?.toInt() ?: 80,
                        updatedAt = rUp.ifBlank { now }
                    )
                )
            }
        }

        // 6. Lưu cài đặt không nhạy cảm (tuyệt đối không đồng bộ API Key hoặc mật khẩu)
        httpJson(
            "$base/settings/general",
            mapToDoc(
                mapOf(
                    "theme_mode" to settings.themeMode,
                    "daily_ai_limit" to settings.dailyAiLimit,
                    "gemini_model" to settings.geminiModel,
                    "ai_learning_enabled" to settings.aiLearningEnabled,
                    "price_drop_alert_percent" to settings.priceDropAlertPercent,
                    "security_block_suspicious_links" to settings.securityBlockSuspiciousLinks,
                    "reminder_default_lead_minutes" to settings.reminderDefaultLeadMinutes,
                    "updatedAt" to now
                )
            ),
            "PATCH",
            token
        )

        storage.updateSettings { it.copy(lastSyncAt = now, firebaseLastStatus = "synced") }
        "Đồng bộ V7 hoàn tất lúc $now"
    }

    suspend fun listDevices(): List<Map<String, Any?>> = withContext(Dispatchers.IO) {
        val (project, uid, token) = ensureSession()
        val base = "https://firestore.googleapis.com/v1/projects/$project/databases/(default)/documents/users/$uid"
        listCollection("$base/devices", token).map { it.second }
    }
}
