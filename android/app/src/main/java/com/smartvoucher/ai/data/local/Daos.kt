package com.smartvoucher.ai.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface GroupDao {
    @Query("SELECT * FROM groups ORDER BY updatedAt DESC")
    fun observeAll(): Flow<List<ZaloGroupEntity>>

    @Query("SELECT * FROM groups ORDER BY updatedAt DESC")
    suspend fun getAll(): List<ZaloGroupEntity>

    @Query("SELECT * FROM groups WHERE enabled = 1")
    suspend fun getEnabled(): List<ZaloGroupEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: ZaloGroupEntity)

    @Query("DELETE FROM groups WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM groups")
    suspend fun clearAll()
}

@Dao
interface PreferenceDao {
    @Query("SELECT * FROM preferences ORDER BY updatedAt DESC")
    fun observeAll(): Flow<List<ShoppingPreferenceEntity>>

    @Query("SELECT * FROM preferences WHERE enabled = 1")
    suspend fun getEnabled(): List<ShoppingPreferenceEntity>

    @Query("SELECT * FROM preferences ORDER BY updatedAt DESC")
    suspend fun getAll(): List<ShoppingPreferenceEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: ShoppingPreferenceEntity)

    @Query("DELETE FROM preferences WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM preferences")
    suspend fun clearAll()
}

@Dao
interface VoucherDao {
    @Query("SELECT * FROM vouchers ORDER BY receivedAt DESC LIMIT 300")
    fun observeAll(): Flow<List<VoucherEntity>>

    @Query("SELECT v.* FROM vouchers v INNER JOIN favorites f ON f.voucherId = v.id ORDER BY v.receivedAt DESC")
    fun observeFavorites(): Flow<List<VoucherEntity>>

    @Query("SELECT * FROM favorites")
    fun observeFavoriteIds(): Flow<List<FavoriteEntity>>

    @Query("SELECT * FROM vouchers WHERE contentHash = :hash LIMIT 1")
    suspend fun findByHash(hash: String): VoucherEntity?

    @Query("SELECT * FROM vouchers ORDER BY receivedAt DESC LIMIT :limit")
    suspend fun getRecent(limit: Int = 200): List<VoucherEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: VoucherEntity)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun addFavorite(fav: FavoriteEntity)

    @Query("DELETE FROM favorites WHERE voucherId = :voucherId")
    suspend fun removeFavorite(voucherId: String)

    @Query("SELECT EXISTS(SELECT 1 FROM favorites WHERE voucherId = :voucherId)")
    suspend fun isFavorite(voucherId: String): Boolean

    @Query("DELETE FROM vouchers WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM vouchers")
    suspend fun clearAll()
}

@Dao
interface NotificationDao {
    @Query("SELECT * FROM notifications ORDER BY receivedAt DESC LIMIT 100")
    fun observeRecent(): Flow<List<NotificationLogEntity>>

    @Query("SELECT EXISTS(SELECT 1 FROM notifications WHERE contentHash = :hash AND receivedAt >= :cutoffIso)")
    suspend fun existsSince(hash: String, cutoffIso: String): Boolean

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(item: NotificationLogEntity)

    @Query("DELETE FROM notifications WHERE receivedAt < :cutoffIso")
    suspend fun deleteOlderThan(cutoffIso: String)

    @Query("DELETE FROM notifications")
    suspend fun clearAll()
}

@Dao
interface UsageDao {
    @Query("SELECT * FROM ai_usage WHERE usageDate = :date LIMIT 1")
    fun observeByDate(date: String): Flow<AiUsageEntity?>

    @Query("SELECT * FROM ai_usage WHERE usageDate = :date LIMIT 1")
    suspend fun getByDate(date: String): AiUsageEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: AiUsageEntity)

    @Query("SELECT * FROM ai_cache WHERE cacheKey = :key LIMIT 1")
    suspend fun getCache(key: String): AiCacheEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun putCache(item: AiCacheEntity)

    @Query("DELETE FROM ai_usage")
    suspend fun clearUsage()

    @Query("DELETE FROM ai_cache")
    suspend fun clearCache()
}

@Dao
interface SyncQueueDao {
    @Query("SELECT COUNT(*) FROM sync_queue WHERE attempts < :maxAttempts")
    fun observePendingCount(maxAttempts: Int = 5): Flow<Int>

    @Query("SELECT * FROM sync_queue WHERE attempts < :maxAttempts ORDER BY createdAt ASC LIMIT :limit")
    suspend fun getPending(limit: Int = 50, maxAttempts: Int = 5): List<SyncQueueEntity>

    @Query("UPDATE sync_queue SET attempts = attempts + 1, lastError = :err, updatedAt = :updatedAt WHERE id = :id")
    suspend fun markAttemptFailed(id: String, err: String, updatedAt: String)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun enqueue(item: SyncQueueEntity)

    @Query("DELETE FROM sync_queue WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM sync_queue")
    suspend fun clearAll()
}

@Dao
interface LogDao {
    @Query("SELECT * FROM logs ORDER BY id DESC LIMIT 100")
    fun observeRecent(): Flow<List<AppLogEntity>>

    @Insert
    suspend fun insert(item: AppLogEntity)

    @Query("DELETE FROM logs")
    suspend fun clearAll()
}

@Dao
interface DiscoveredGroupDao {
    @Query("SELECT * FROM discovered_groups ORDER BY lastSeenAt DESC LIMIT 30")
    fun observeAll(): Flow<List<DiscoveredGroupEntity>>

    @Query("SELECT * FROM discovered_groups WHERE zaloName = :name LIMIT 1")
    suspend fun find(name: String): DiscoveredGroupEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: DiscoveredGroupEntity)

    @Query("DELETE FROM discovered_groups")
    suspend fun clearAll()
}

// ==================== V7.0 Full Edition DAOs ====================

@Dao
interface PriceHistoryDao {
    @Query("SELECT * FROM price_history ORDER BY recordedAt DESC LIMIT 300")
    fun observeAll(): Flow<List<PriceHistoryEntity>>

    @Query("SELECT * FROM price_history WHERE canonicalKey = :key ORDER BY recordedAt ASC")
    suspend fun listByCanonicalKey(key: String): List<PriceHistoryEntity>

    @Query("SELECT * FROM price_history ORDER BY recordedAt DESC LIMIT :limit")
    suspend fun getRecent(limit: Int = 300): List<PriceHistoryEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: PriceHistoryEntity)

    @Query("DELETE FROM price_history")
    suspend fun clearAll()
}

@Dao
interface WishlistDao {
    @Query("SELECT * FROM wishlist_items ORDER BY updatedAt DESC")
    fun observeAll(): Flow<List<WishlistItemEntity>>

    @Query("SELECT * FROM wishlist_items ORDER BY updatedAt DESC")
    suspend fun getAll(): List<WishlistItemEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: WishlistItemEntity)

    @Query("DELETE FROM wishlist_items WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM wishlist_items")
    suspend fun clearAll()
}

@Dao
interface ReminderDao {
    @Query("SELECT * FROM reminders ORDER BY triggerAt ASC")
    fun observeAll(): Flow<List<ReminderEntity>>

    @Query("SELECT * FROM reminders WHERE status = 'PENDING' ORDER BY triggerAt ASC")
    suspend fun getPending(): List<ReminderEntity>

    @Query("SELECT * FROM reminders ORDER BY triggerAt ASC")
    suspend fun getAll(): List<ReminderEntity>

    @Query("SELECT * FROM reminders WHERE id = :id LIMIT 1")
    suspend fun findById(id: String): ReminderEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: ReminderEntity)

    @Query("UPDATE reminders SET status = :status, firedAt = :firedAt, updatedAt = :updatedAt WHERE id = :id")
    suspend fun updateStatus(id: String, status: String, firedAt: String?, updatedAt: String)

    @Query("DELETE FROM reminders WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM reminders")
    suspend fun clearAll()
}

@Dao
interface AiLearningDao {
    @Query("SELECT * FROM ai_learning_events ORDER BY createdAt DESC LIMIT 300")
    fun observeAll(): Flow<List<AiLearningEventEntity>>

    @Query("SELECT * FROM ai_learning_events ORDER BY createdAt DESC LIMIT 500")
    suspend fun getAll(): List<AiLearningEventEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(item: AiLearningEventEntity)

    @Query("DELETE FROM ai_learning_events")
    suspend fun clearAll()
}

@Dao
interface BudgetDao {
    @Query("SELECT * FROM budgets ORDER BY periodMonth DESC, category ASC")
    fun observeAll(): Flow<List<BudgetEntity>>

    @Query("SELECT * FROM budgets ORDER BY periodMonth DESC, category ASC")
    suspend fun getAll(): List<BudgetEntity>

    @Query("SELECT * FROM budgets WHERE category = :category AND periodMonth = :periodMonth LIMIT 1")
    suspend fun find(category: String, periodMonth: String): BudgetEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: BudgetEntity)

    @Query("DELETE FROM budgets WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM budgets")
    suspend fun clearAll()
}

@Dao
interface TombstoneDao {
    @Query("SELECT * FROM tombstones ORDER BY deletedAt DESC")
    suspend fun getAll(): List<TombstoneEntity>

    @Query("SELECT EXISTS(SELECT 1 FROM tombstones WHERE entityType = :entityType AND entityId = :entityId)")
    suspend fun exists(entityType: String, entityId: String): Boolean

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: TombstoneEntity)

    @Query("DELETE FROM tombstones WHERE entityType = :entityType AND entityId = :entityId")
    suspend fun remove(entityType: String, entityId: String)

    @Query("DELETE FROM tombstones")
    suspend fun clearAll()
}

@Dao
interface SecurityScanDao {
    @Query("SELECT * FROM security_scans ORDER BY scannedAt DESC LIMIT 100")
    fun observeRecent(): Flow<List<SecurityScanEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(item: SecurityScanEntity)

    @Query("DELETE FROM security_scans")
    suspend fun clearAll()
}
