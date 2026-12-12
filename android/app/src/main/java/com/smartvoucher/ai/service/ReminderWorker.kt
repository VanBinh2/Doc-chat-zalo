package com.smartvoucher.ai.service

import android.Manifest
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.smartvoucher.ai.MainActivity
import com.smartvoucher.ai.R
import com.smartvoucher.ai.SmartVoucherApp
import com.smartvoucher.ai.data.local.ReminderEntity
import java.time.Duration
import java.time.Instant
import java.util.concurrent.TimeUnit

/**
 * Worker thực thi nhắc nhở Flash Sale / hết hạn voucher qua WorkManager.
 * Lưu ý kỹ thuật Android: Doze Mode và trình tiết kiệm pin OEM có thể làm thông báo trễ vài phút;
 * ứng dụng không dùng quyền SCHEDULE_EXACT_ALARM nhạy cảm để giữ tính an toàn 0đ/tháng.
 */
class ReminderWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        // RC5: giữ dữ liệu lịch cũ nhưng không phát thông báo theo lịch.
        return Result.success()
    }

    @SuppressLint("MissingPermission")
    private fun showReminderNotification(r: ReminderEntity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(applicationContext, Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            if (!granted) return
        }
        val manager = applicationContext.getSystemService(NotificationManager::class.java) ?: return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Nhắc nhở Flash Sale & Voucher",
            NotificationManager.IMPORTANCE_HIGH
        )
        manager.createNotificationChannel(channel)

        val openIntent = Intent(applicationContext, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            if (!r.voucherId.isNullOrBlank()) putExtra("voucher_id", r.voucherId)
        }
        val pi = PendingIntent.getActivity(
            applicationContext,
            r.notificationKey.hashCode(),
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val notif = NotificationCompat.Builder(applicationContext, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_launcher_fg)
            .setContentTitle(r.title)
            .setContentText(r.message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(r.message))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(pi)
            .build()

        manager.notify(r.notificationKey.hashCode(), notif)
    }

    companion object {
        const val KEY_REMINDER_ID = "reminder_id"
        const val CHANNEL_ID = "smart_voucher_reminders_v7"

        fun schedule(context: Context, reminder: ReminderEntity) {
            if (reminder.status != "PENDING") return
            val delayMs = runCatching {
                Duration.between(Instant.now(), Instant.parse(reminder.triggerAt)).toMillis()
            }.getOrDefault(0L).coerceAtLeast(1000L)

            val req = OneTimeWorkRequestBuilder<ReminderWorker>()
                .setInitialDelay(delayMs, TimeUnit.MILLISECONDS)
                .setInputData(workDataOf(KEY_REMINDER_ID to reminder.id))
                .build()

            WorkManager.getInstance(context).enqueueUniqueWork(
                "reminder_${reminder.id}",
                ExistingWorkPolicy.REPLACE,
                req
            )
        }

        fun cancel(context: Context, reminderId: String) {
            WorkManager.getInstance(context).cancelUniqueWork("reminder_$reminderId")
        }
    }
}
