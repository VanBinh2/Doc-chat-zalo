package com.smartvoucher.ai.data.local

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import java.io.File

@Database(
    entities = [
        ZaloGroupEntity::class,
        ShoppingPreferenceEntity::class,
        KeywordEntity::class,
        NotificationLogEntity::class,
        VoucherEntity::class,
        FavoriteEntity::class,
        SettingEntity::class,
        AiUsageEntity::class,
        AiCacheEntity::class,
        SyncQueueEntity::class,
        DeviceEntity::class,
        AppLogEntity::class,
        DiscoveredGroupEntity::class,
        PriceHistoryEntity::class,
        WishlistItemEntity::class,
        ReminderEntity::class,
        AiLearningEventEntity::class,
        BudgetEntity::class,
        TombstoneEntity::class,
        SecurityScanEntity::class
    ],
    version = 2,
    exportSchema = true
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun groupDao(): GroupDao
    abstract fun preferenceDao(): PreferenceDao
    abstract fun voucherDao(): VoucherDao
    abstract fun notificationDao(): NotificationDao
    abstract fun usageDao(): UsageDao
    abstract fun syncQueueDao(): SyncQueueDao
    abstract fun logDao(): LogDao
    abstract fun discoveredGroupDao(): DiscoveredGroupDao
    abstract fun priceHistoryDao(): PriceHistoryDao
    abstract fun wishlistDao(): WishlistDao
    abstract fun reminderDao(): ReminderDao
    abstract fun aiLearningDao(): AiLearningDao
    abstract fun budgetDao(): BudgetDao
    abstract fun tombstoneDao(): TombstoneDao
    abstract fun securityScanDao(): SecurityScanDao

    companion object {
        const val DB_NAME = "smart_voucher_v6.db"

        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `price_history` (
                        `id` TEXT NOT NULL,
                        `canonicalKey` TEXT NOT NULL,
                        `productName` TEXT NOT NULL,
                        `brand` TEXT,
                        `variant` TEXT,
                        `category` TEXT NOT NULL,
                        `platform` TEXT,
                        `originalPrice` INTEGER,
                        `salePrice` INTEGER NOT NULL,
                        `discountPercent` INTEGER,
                        `voucherCode` TEXT,
                        `sourceVoucherId` TEXT,
                        `recordedAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_price_history_canonicalKey_recordedAt` ON `price_history` (`canonicalKey`, `recordedAt`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `wishlist_items` (
                        `id` TEXT NOT NULL,
                        `productName` TEXT NOT NULL,
                        `canonicalKey` TEXT NOT NULL,
                        `brand` TEXT,
                        `category` TEXT NOT NULL,
                        `targetPrice` INTEGER,
                        `maxPrice` INTEGER,
                        `preferredPlatform` TEXT,
                        `notes` TEXT NOT NULL,
                        `notifyOnDrop` INTEGER NOT NULL,
                        `lastMatchedPrice` INTEGER,
                        `lastMatchedAt` TEXT,
                        `createdAt` TEXT NOT NULL,
                        `updatedAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_wishlist_items_canonicalKey` ON `wishlist_items` (`canonicalKey`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `reminders` (
                        `id` TEXT NOT NULL,
                        `voucherId` TEXT,
                        `title` TEXT NOT NULL,
                        `message` TEXT NOT NULL,
                        `triggerAt` TEXT NOT NULL,
                        `leadMinutes` INTEGER NOT NULL,
                        `repeatRule` TEXT NOT NULL,
                        `status` TEXT NOT NULL,
                        `notificationKey` TEXT NOT NULL,
                        `firedAt` TEXT,
                        `createdAt` TEXT NOT NULL,
                        `updatedAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_reminders_status_triggerAt` ON `reminders` (`status`, `triggerAt`)")
                db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS `index_reminders_notificationKey` ON `reminders` (`notificationKey`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `ai_learning_events` (
                        `id` TEXT NOT NULL,
                        `voucherId` TEXT,
                        `canonicalKey` TEXT NOT NULL,
                        `category` TEXT NOT NULL,
                        `brand` TEXT,
                        `platform` TEXT,
                        `salePrice` INTEGER,
                        `action` TEXT NOT NULL,
                        `weightDelta` REAL NOT NULL,
                        `createdAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_ai_learning_events_createdAt` ON `ai_learning_events` (`createdAt`)")
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_ai_learning_events_voucherId` ON `ai_learning_events` (`voucherId`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `budgets` (
                        `id` TEXT NOT NULL,
                        `category` TEXT NOT NULL,
                        `periodMonth` TEXT NOT NULL,
                        `monthlyLimit` INTEGER NOT NULL,
                        `spentEstimate` INTEGER NOT NULL,
                        `alertThresholdPercent` INTEGER NOT NULL,
                        `updatedAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS `index_budgets_category_periodMonth` ON `budgets` (`category`, `periodMonth`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `tombstones` (
                        `id` TEXT NOT NULL,
                        `entityType` TEXT NOT NULL,
                        `entityId` TEXT NOT NULL,
                        `deletedAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS `index_tombstones_entityType_entityId` ON `tombstones` (`entityType`, `entityId`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `security_scans` (
                        `id` TEXT NOT NULL,
                        `targetUrl` TEXT NOT NULL,
                        `domain` TEXT NOT NULL,
                        `riskLevel` TEXT NOT NULL,
                        `flagsJson` TEXT NOT NULL,
                        `recommendations` TEXT NOT NULL,
                        `blockedAutoOpen` INTEGER NOT NULL,
                        `scannedAt` TEXT NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_security_scans_scannedAt` ON `security_scans` (`scannedAt`)")
            }
        }

        private fun backupPreMigrationIfNeeded(context: Context) {
            runCatching {
                val dbFile = context.getDatabasePath(DB_NAME)
                if (!dbFile.exists()) return
                val currentVersion = SQLiteDatabase.openDatabase(
                    dbFile.absolutePath,
                    null,
                    SQLiteDatabase.OPEN_READONLY
                ).use { it.version }
                if (currentVersion in 1 until 2) {
                    val backupDir = File(context.filesDir, "backups").apply { mkdirs() }
                    val backupFile = File(backupDir, "pre_v7_migration_${System.currentTimeMillis()}.db")
                    dbFile.copyTo(backupFile, overwrite = true)
                    listOf("-wal", "-shm").forEach { suffix ->
                        val aux = File(dbFile.absolutePath + suffix)
                        if (aux.exists()) {
                            aux.copyTo(File(backupFile.absolutePath + suffix), overwrite = true)
                        }
                    }
                }
            }
        }

        @Volatile
        private var INSTANCE: AppDatabase? = null

        fun getInstance(context: Context): AppDatabase {
            return INSTANCE ?: synchronized(this) {
                INSTANCE ?: run {
                    backupPreMigrationIfNeeded(context.applicationContext)
                    Room.databaseBuilder(
                        context.applicationContext,
                        AppDatabase::class.java,
                        DB_NAME
                    )
                        .addMigrations(MIGRATION_1_2)
                        .build()
                        .also { INSTANCE = it }
                }
            }
        }

        fun resetInstanceForRestore() {
            synchronized(this) {
                INSTANCE?.close()
                INSTANCE = null
            }
        }
    }
}
