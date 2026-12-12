package com.smartvoucher.ai.data.local

import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey

/** Nhóm Zalo được người dùng cấu hình theo dõi. */
@Entity(
    tableName = "groups",
    indices = [Index(value = ["zaloName"], unique = true)]
)
data class ZaloGroupEntity(
    @PrimaryKey val id: String,
    val zaloName: String,
    val displayName: String,
    val enabled: Boolean = true,
    val useGlobalPreferences: Boolean = true,
    val customNeeds: String = "",
    val priorityKeywordsJson: String = "[]",
    val excludeKeywordsJson: String = "[]",
    val categoriesJson: String = "[]",
    val minPrice: Long? = null,
    val maxPrice: Long? = null,
    val minDiscountPercent: Int? = null,
    val priorityLevel: String = "MEDIUM",
    val createdAt: String,
    val updatedAt: String
)

/** Nhu cầu mua sắm của người dùng (hỗ trợ ngôn ngữ tự nhiên). */
@Entity(tableName = "preferences")
data class ShoppingPreferenceEntity(
    @PrimaryKey val id: String,
    val name: String,
    val naturalText: String = "",
    val productName: String = "",
    val category: String = "Khác",
    val brand: String = "",
    val minPrice: Long? = null,
    val maxPrice: Long? = null,
    val minDiscountPercent: Int? = null,
    val platform: String = "",
    val requiredKeywordsJson: String = "[]",
    val excludeKeywordsJson: String = "[]",
    val priorityLevel: String = "MEDIUM",
    val groupIdsJson: String = "[]",
    val enabled: Boolean = true,
    val createdAt: String,
    val updatedAt: String
)

@Entity(
    tableName = "keywords",
    indices = [Index(value = ["word"], unique = true)]
)
data class KeywordEntity(
    @PrimaryKey val id: String,
    val word: String,
    val wordType: String = "PRIORITY",
    val category: String = "",
    val enabled: Boolean = true,
    val createdAt: String
)

@Entity(
    tableName = "notifications",
    indices = [Index(value = ["contentHash", "receivedAt"]), Index(value = ["status"])]
)
data class NotificationLogEntity(
    @PrimaryKey val id: String,
    val sourceApp: String,
    val notificationKey: String,
    val groupNameRaw: String,
    val senderName: String,
    val title: String,
    val content: String,
    val expandedContent: String,
    val contentHash: String,
    val status: String,
    val matchedGroupId: String?,
    val voucherId: String?,
    val receivedAt: String
)

@Entity(
    tableName = "vouchers",
    indices = [
        Index(value = ["contentHash"], unique = true),
        Index(value = ["receivedAt"]),
        Index(value = ["category"])
    ]
)
data class VoucherEntity(
    @PrimaryKey val id: String,
    val productName: String,
    val category: String,
    val brand: String?,
    val originalPrice: Long?,
    val salePrice: Long?,
    val discountPercent: Int?,
    val voucherCode: String?,
    val platform: String?,
    val productUrl: String?,
    val receivedAt: String,
    val expiryDate: String?,
    val sourceGroupId: String,
    val sourceGroupName: String,
    val matchScore: Double,
    val analysisMethod: String,
    val confidence: Double,
    val reason: String,
    val rawMessage: String,
    val contentHash: String,
    val updatedAt: String
)

@Entity(
    tableName = "favorites",
    foreignKeys = [
        ForeignKey(
            entity = VoucherEntity::class,
            parentColumns = ["id"],
            childColumns = ["voucherId"],
            onDelete = ForeignKey.CASCADE
        )
    ]
)
data class FavoriteEntity(
    @PrimaryKey val voucherId: String,
    val createdAt: String
)

@Entity(tableName = "settings")
data class SettingEntity(
    @PrimaryKey val key: String,
    val value: String,
    val updatedAt: String
)

@Entity(tableName = "ai_usage")
data class AiUsageEntity(
    @PrimaryKey val usageDate: String,
    val callCount: Int = 0,
    val cacheHits: Int = 0,
    val offlineFallbacks: Int = 0,
    val updatedAt: String
)

@Entity(tableName = "ai_cache")
data class AiCacheEntity(
    @PrimaryKey val cacheKey: String,
    val resultJson: String,
    val createdAt: String
)

@Entity(tableName = "sync_queue")
data class SyncQueueEntity(
    @PrimaryKey val id: String,
    val entityType: String,
    val entityId: String,
    val operation: String,
    val payloadJson: String,
    val attempts: Int = 0,
    val lastError: String = "",
    val createdAt: String,
    val updatedAt: String
)

@Entity(tableName = "devices")
data class DeviceEntity(
    @PrimaryKey val deviceId: String,
    val deviceName: String,
    val platform: String = "Android",
    val appVersion: String = "7.0.1",
    val lastSeenAt: String
)

@Entity(tableName = "logs")
data class AppLogEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val level: String,
    val component: String,
    val message: String,
    val createdAt: String
)

@Entity(tableName = "discovered_groups")
data class DiscoveredGroupEntity(
    @PrimaryKey val zaloName: String,
    val sampleTitle: String,
    val seenCount: Int,
    val lastSeenAt: String
)

// ==================== V7.0 Full Edition Entities ====================

@Entity(
    tableName = "price_history",
    indices = [Index(value = ["canonicalKey", "recordedAt"])]
)
data class PriceHistoryEntity(
    @PrimaryKey val id: String,
    val canonicalKey: String,
    val productName: String,
    val brand: String?,
    val variant: String?,
    val category: String,
    val platform: String?,
    val originalPrice: Long?,
    val salePrice: Long,
    val discountPercent: Int?,
    val voucherCode: String?,
    val sourceVoucherId: String?,
    val recordedAt: String
)

@Entity(
    tableName = "wishlist_items",
    indices = [Index(value = ["canonicalKey"])]
)
data class WishlistItemEntity(
    @PrimaryKey val id: String,
    val productName: String,
    val canonicalKey: String,
    val brand: String?,
    val category: String,
    val targetPrice: Long?,
    val maxPrice: Long?,
    val preferredPlatform: String?,
    val notes: String,
    val notifyOnDrop: Boolean = true,
    val lastMatchedPrice: Long? = null,
    val lastMatchedAt: String? = null,
    val createdAt: String,
    val updatedAt: String
)

@Entity(
    tableName = "reminders",
    indices = [
        Index(value = ["status", "triggerAt"]),
        Index(value = ["notificationKey"], unique = true)
    ]
)
data class ReminderEntity(
    @PrimaryKey val id: String,
    val voucherId: String?,
    val title: String,
    val message: String,
    val triggerAt: String,
    val leadMinutes: Int = 15,
    val repeatRule: String = "ONCE",
    val status: String = "PENDING",
    val notificationKey: String,
    val firedAt: String? = null,
    val createdAt: String,
    val updatedAt: String
)

@Entity(
    tableName = "ai_learning_events",
    indices = [Index(value = ["createdAt"]), Index(value = ["voucherId"])]
)
data class AiLearningEventEntity(
    @PrimaryKey val id: String,
    val voucherId: String?,
    val canonicalKey: String,
    val category: String,
    val brand: String?,
    val platform: String?,
    val salePrice: Long?,
    val action: String, // FAVORITE | NOT_INTERESTED | PURCHASED | SKIPPED
    val weightDelta: Double = 1.0,
    val createdAt: String
)

@Entity(
    tableName = "budgets",
    indices = [Index(value = ["category", "periodMonth"], unique = true)]
)
data class BudgetEntity(
    @PrimaryKey val id: String,
    val category: String,
    val periodMonth: String,
    val monthlyLimit: Long,
    val spentEstimate: Long = 0L,
    val alertThresholdPercent: Int = 80,
    val updatedAt: String
)

@Entity(
    tableName = "tombstones",
    indices = [Index(value = ["entityType", "entityId"], unique = true)]
)
data class TombstoneEntity(
    @PrimaryKey val id: String,
    val entityType: String,
    val entityId: String,
    val deletedAt: String
)

@Entity(
    tableName = "security_scans",
    indices = [Index(value = ["scannedAt"])]
)
data class SecurityScanEntity(
    @PrimaryKey val id: String,
    val targetUrl: String,
    val domain: String,
    val riskLevel: String, // SAFE | MEDIUM | HIGH
    val flagsJson: String,
    val recommendations: String,
    val blockedAutoOpen: Boolean = false,
    val scannedAt: String
)
