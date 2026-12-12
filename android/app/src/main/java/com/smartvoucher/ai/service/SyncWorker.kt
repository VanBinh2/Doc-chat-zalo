package com.smartvoucher.ai.service

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.smartvoucher.ai.SmartVoucherApp

/** Worker chạy nền tự động đồng bộ hàng đợi Offline lên Firebase khi có mạng trở lại. */
class SyncWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val app = applicationContext as SmartVoucherApp
        val settings = app.repository.storage.getSettings()
        if (!settings.firebaseEnabled) return Result.success()
        return try {
            app.repository.firebase.flushQueue()
            Result.success()
        } catch (_: Exception) {
            if (runAttemptCount < 4) Result.retry() else Result.failure()
        }
    }
}
