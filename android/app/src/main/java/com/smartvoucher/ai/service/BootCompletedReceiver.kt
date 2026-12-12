package com.smartvoucher.ai.service

import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.service.notification.NotificationListenerService
import com.smartvoucher.ai.SmartVoucherApp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/** Yêu cầu hệ thống kết nối lại NotificationListenerService, khôi phục nhắc nhở và xả hàng đợi đồng bộ sau khi khởi động lại máy. */
class BootCompletedReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            NotificationListenerService.requestRebind(
                ComponentName(context, ZaloNotificationListener::class.java)
            )
            val app = context.applicationContext as? SmartVoucherApp ?: return
            app.repository.scheduleBackgroundSync()
            val pendingResult = goAsync()
            CoroutineScope(Dispatchers.IO).launch {
                try {
                    app.repository.restorePendingReminders()
                } finally {
                    pendingResult.finish()
                }
            }
        }
    }
}
