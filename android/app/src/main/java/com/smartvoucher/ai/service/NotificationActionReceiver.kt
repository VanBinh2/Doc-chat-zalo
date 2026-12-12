package com.smartvoucher.ai.service

import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.widget.Toast
import com.smartvoucher.ai.SmartVoucherApp
import com.smartvoucher.ai.data.local.FavoriteEntity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.time.Instant

/** Xử lý các nút hành động trực tiếp trên thông báo (Sao chép mã, Lưu yêu thích). */
class NotificationActionReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            ACTION_COPY_CODE -> {
                val code = intent.getStringExtra("code").orEmpty()
                if (code.isNotBlank()) {
                    val cb = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                    cb.setPrimaryClip(ClipData.newPlainText("Voucher Code", code))
                    Toast.makeText(context, "Đã sao chép mã: $code", Toast.LENGTH_SHORT).show()
                }
            }
            ACTION_FAVORITE -> {
                val vid = intent.getStringExtra("voucher_id").orEmpty()
                if (vid.isNotBlank()) {
                    val app = context.applicationContext as SmartVoucherApp
                    CoroutineScope(Dispatchers.IO).launch {
                        app.db.voucherDao().addFavorite(FavoriteEntity(vid, Instant.now().toString()))
                    }
                    Toast.makeText(context, "Đã lưu vào Yêu thích", Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    companion object {
        const val ACTION_COPY_CODE = "com.smartvoucher.ai.ACTION_COPY_CODE"
        const val ACTION_FAVORITE = "com.smartvoucher.ai.ACTION_FAVORITE"
    }
}
