package com.smartvoucher.ai

import android.app.Application
import com.smartvoucher.ai.data.local.AppDatabase
import com.smartvoucher.ai.data.local.SecureStorage
import com.smartvoucher.ai.data.remote.FirebaseSyncClient
import com.smartvoucher.ai.data.remote.GeminiClient
import com.smartvoucher.ai.data.repository.VoucherRepository

class SmartVoucherApp : Application() {
    val db: AppDatabase by lazy { AppDatabase.getInstance(this) }
    val storage: SecureStorage by lazy { SecureStorage(this) }
    val geminiClient: GeminiClient by lazy { GeminiClient(db, storage) }
    val firebaseClient: FirebaseSyncClient by lazy { FirebaseSyncClient(db, storage) }
    val repository: VoucherRepository by lazy {
        VoucherRepository(this, db, storage, geminiClient, firebaseClient)
    }
}
