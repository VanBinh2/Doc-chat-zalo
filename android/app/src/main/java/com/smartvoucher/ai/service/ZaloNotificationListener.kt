package com.smartvoucher.ai.service

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.smartvoucher.ai.MainActivity
import com.smartvoucher.ai.R
import com.smartvoucher.ai.SmartVoucherApp
import com.smartvoucher.ai.data.local.AppLogEntity
import com.smartvoucher.ai.data.local.VoucherEntity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.LocalTime
import java.time.format.DateTimeFormatter

/**
 * Lắng nghe thông báo Zalo do Android cung cấp (không Accessibility Service, không đăng nhập Zalo).
 * Hỗ trợ MessagingStyle (nhiều tin nhắn), InboxStyle (thu gọn) và thông báo thông minh.
 */
class ZaloNotificationListener : NotificationListenerService() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate() {
        super.onCreate()
        ensureNotificationChannel()
    }

    override fun onListenerConnected() {
        super.onListenerConnected()
        scope.launch {
            val app = applicationContext as SmartVoucherApp
            app.db.logDao().insert(
                AppLogEntity(
                    level = "INFO",
                    component = "NotificationListener",
                    message = "Đã kết nối NotificationListenerService thành công.",
                    createdAt = Instant.now().toString()
                )
            )
        }
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        scope.launch {
            val app = applicationContext as SmartVoucherApp
            app.db.logDao().insert(
                AppLogEntity(
                    level = "WARNING",
                    component = "NotificationListener",
                    message = "Quyền đọc thông báo bị ngắt hoặc hệ thống tạm thu hồi.",
                    createdAt = Instant.now().toString()
                )
            )
        }
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null || sbn.packageName != "com.zing.zalo") return
        val notification = sbn.notification ?: return
        // Bỏ qua thông báo tóm tắt nhóm hệ thống nếu không chứa nội dung tin thật
        if ((notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0) {
            val extras = notification.extras ?: return
            val hasLines = extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES)?.isNotEmpty() == true
            val hasMsgs = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                extras.getParcelableArray(Notification.EXTRA_MESSAGES)?.isNotEmpty() == true
            } else false
            if (!hasLines && !hasMsgs) return
        }

        val extras = notification.extras ?: Bundle.EMPTY
        val title = extras.getCharSequence(Notification.EXTRA_TITLE, "").toString()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT, "").toString()
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT, "").toString()
        val subText = extras.getCharSequence(Notification.EXTRA_SUB_TEXT, "").toString()
        val convTitle = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE, "").toString()
        } else ""

        // Trích xuất nhiều tin nhắn nếu Zalo đóng gói dạng MessagingStyle hoặc InboxStyle
        val messageChunks = extractMultiMessages(extras, text, bigText)
        val sbnKey = sbn.key ?: "${sbn.id}-${sbn.postTime}"

        scope.launch {
            val app = applicationContext as SmartVoucherApp
            val settings = app.repository.storage.getSettings()
            var anyTrackedGroup = false
            for (chunk in messageChunks) {
                try {
                    val (status, voucher, _) = app.repository.processIncomingMessage(
                        sourceApp = sbn.packageName,
                        title = title,
                        content = chunk,
                        expandedContent = bigText,
                        subText = subText,
                        conversationTitle = convTitle,
                        notificationKey = sbnKey
                    )
                    if (status in listOf("PROCESSED", "IGNORED_NO_MATCH", "IGNORED_DUPLICATE")) {
                        anyTrackedGroup = true
                    }
                    if (status == "PROCESSED" && voucher != null) {
                        if (!isWithinDnd(settings.dndEnabled, settings.dndStart, settings.dndEnd)) {
                            showSmartNotification(voucher, settings.notifySound, settings.notifyVibrate, notification.contentIntent)
                        }
                    }
                } catch (e: Exception) {
                    app.db.logDao().insert(
                        AppLogEntity(
                            level = "ERROR",
                            component = "ZaloListener",
                            message = "Lỗi xử lý thông báo: ${e.message}",
                            createdAt = Instant.now().toString()
                        )
                    )
                }
            }
            // Chỉ ẩn thông báo gốc Zalo SAU KHI đã đọc toàn bộ dữ liệu và CHỈ cho nhóm đang theo dõi
            if (anyTrackedGroup && settings.suppressNativeZaloNotification && !sbn.key.isNullOrBlank()) {
                try {
                    cancelNotification(sbn.key)
                } catch (_: Exception) {
                }
            }
        }
    }

    private fun extractMultiMessages(extras: Bundle, text: String, bigText: String): List<String> {
        val chunks = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            val msgs = extras.getParcelableArray(Notification.EXTRA_MESSAGES)
            if (!msgs.isNullOrEmpty()) {
                for (item in msgs) {
                    if (item is Bundle) {
                        val sender = item.getCharSequence("sender", "").toString()
                        val body = item.getCharSequence("text", "").toString()
                        if (body.isNotBlank()) {
                            chunks.add(if (sender.isNotBlank()) "$sender: $body" else body)
                        }
                    }
                }
            }
        }
        if (chunks.isEmpty()) {
            val lines = extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES)
            if (!lines.isNullOrEmpty()) {
                for (ln in lines) {
                    val s = ln?.toString()?.trim().orEmpty()
                    if (s.isNotBlank()) chunks.add(s)
                }
            }
        }
        if (chunks.isEmpty()) {
            val single = bigText.ifBlank { text }.trim()
            if (single.isNotBlank()) chunks.add(single)
        }
        return chunks.distinct()
    }

    private fun isWithinDnd(enabled: Boolean, startStr: String, endStr: String): Boolean {
        if (!enabled) return false
        return try {
            val fmt = DateTimeFormatter.ofPattern("HH:mm")
            val now = LocalTime.now()
            val start = LocalTime.parse(startStr, fmt)
            val end = LocalTime.parse(endStr, fmt)
            if (!start.isAfter(end)) !now.isBefore(start) && !now.isAfter(end)
            else !now.isBefore(start) || !now.isAfter(end)
        } catch (_: Exception) {
            false
        }
    }

    private fun ensureNotificationChannel() {
        val manager = getSystemService(NotificationManager::class.java) ?: return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Voucher phù hợp từ Zalo",
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = "Thông báo ưu tiên khi phát hiện sản phẩm hoặc mã giảm giá khớp nhu cầu"
        }
        manager.createNotificationChannel(channel)
    }

    @SuppressLint("MissingPermission")
    private suspend fun showSmartNotification(voucher: VoucherEntity, sound: Boolean, vibrate: Boolean, originalIntent: PendingIntent?) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            if (!granted) return
        }
        val manager = getSystemService(NotificationManager::class.java) ?: return
        val notifId = voucher.contentHash.hashCode()

        val openAppIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra("voucher_id", voucher.id)
        }
        val openAppPending = PendingIntent.getActivity(
            this, notifId, openAppIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val priceLabel = voucher.salePrice?.let { "%,dđ".format(it).replace(',', '.') } ?: "Xem giá"
        val discLabel = voucher.discountPercent?.let { " (-$it%)" } ?: ""
        val codeLabel = voucher.voucherCode?.let { " • Mã: $it" } ?: ""
        val title = "${voucher.productName.take(45)} • $priceLabel$discLabel"
        val body = "[${voucher.sourceGroupName}]$codeLabel\n${voucher.reason}"

        val builder = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_launcher_fg)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(originalIntent ?: openAppPending)
            .addAction(0, "Xem voucher", openAppPending)

        if (!sound) builder.setSilent(true)
        if (!vibrate) builder.setVibrate(longArrayOf(0L))

        if (!voucher.voucherCode.isNullOrBlank()) {
            val copyIntent = Intent(this, NotificationActionReceiver::class.java).apply {
                action = NotificationActionReceiver.ACTION_COPY_CODE
                putExtra("code", voucher.voucherCode)
                putExtra("notif_id", notifId)
            }
            val copyPi = PendingIntent.getBroadcast(
                this, notifId + 1, copyIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            builder.addAction(0, "Sao chép mã", copyPi)
        }

        val favIntent = Intent(this, NotificationActionReceiver::class.java).apply {
            action = NotificationActionReceiver.ACTION_FAVORITE
            putExtra("voucher_id", voucher.id)
            putExtra("notif_id", notifId)
        }
        val favPi = PendingIntent.getBroadcast(
            this, notifId + 2, favIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        builder.addAction(0, "Yêu thích", favPi)

        val settings = (applicationContext as SmartVoucherApp).repository.storage.getSettings()
        if (!voucher.productUrl.isNullOrBlank()) {
            val scan = com.smartvoucher.ai.domain.V7Engines.scanUrl(voucher.productUrl)
            val blockDirect = settings.securityBlockSuspiciousLinks && scan.blockedAutoOpen
            if (!blockDirect) {
                val safeUrl = if (voucher.productUrl.startsWith("http://", true) || voucher.productUrl.startsWith("https://", true)) {
                    voucher.productUrl
                } else {
                    "https://${voucher.productUrl}"
                }
                val linkIntent = Intent(Intent.ACTION_VIEW, Uri.parse(safeUrl)).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK
                }
                val linkPi = PendingIntent.getActivity(
                    this, notifId + 3, linkIntent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
                )
                builder.addAction(0, "Mở link", linkPi)
            }
        }

        manager.notify(notifId, builder.build())
    }

    companion object {
        const val CHANNEL_ID = "smart_voucher_deals_v6"
    }
}
