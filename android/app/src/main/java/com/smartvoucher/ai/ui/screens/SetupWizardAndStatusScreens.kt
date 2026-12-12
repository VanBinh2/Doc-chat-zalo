package com.smartvoucher.ai.ui.screens

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.navigation.NavController
import com.smartvoucher.ai.ui.viewmodel.MainViewModel

fun openExternalBrowser(context: Context, url: String) {
    runCatching {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    }.onFailure {
        Toast.makeText(context, "Không mở được trình duyệt: $url", Toast.LENGTH_SHORT).show()
    }
}

@Composable
fun FirebaseConfigSnippetDialog(
    onDismiss: () -> Unit,
    onApply: (projectId: String, webKey: String, appId: String, authDomain: String) -> Unit,
    viewModel: MainViewModel
) {
    var rawText by remember { mutableStateOf("") }
    var parseErr by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Dán firebaseConfig (JS / JSON)") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "Dán đoạn `const firebaseConfig = { ... };` hoặc JSON sao chép từ Firebase Console. Hệ thống tách an toàn bằng regex, không thực thi mã.",
                    style = MaterialTheme.typography.bodySmall
                )
                OutlinedTextField(
                    value = rawText,
                    onValueChange = { rawText = it; parseErr = "" },
                    label = { Text("Đoạn mã firebaseConfig") },
                    minLines = 5,
                    modifier = Modifier.fillMaxWidth()
                )
                if (parseErr.isNotBlank()) {
                    Text(parseErr, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                }
            }
        },
        confirmButton = {
            Button(onClick = {
                val parsed = viewModel.importFirebaseConfigSnippet(rawText)
                if (parsed == null || (parsed.projectId.isBlank() && parsed.webApiKey.isBlank())) {
                    parseErr = "Không tìm thấy projectId hoặc apiKey trong đoạn cấu hình."
                } else {
                    onApply(parsed.projectId, parsed.webApiKey, parsed.appId, parsed.authDomain)
                    onDismiss()
                }
            }) { Text("Điền tự động") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Hủy") }
        }
    )
}

@Composable
fun FirebaseGuideDialog(onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Hướng dẫn Firebase Spark (0đ)") },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text("1. Tạo dự án trên Firebase Console ở gói Spark (Miễn phí, không cần thẻ).", fontWeight = FontWeight.Medium)
                Text("2. Vào Authentication -> Sign-in method -> Bật Email/Password.")
                Text("3. Vào Firestore Database -> Create database -> Chế độ Production -> dán nội dung firebase/firestore.rules.")
                Text("4. Vào Project Settings -> Your apps (Web app) -> sao chép `firebaseConfig` (apiKey, projectId, appId, authDomain).")
                Text("5. Lưu ý: Firebase Web API Key khác hoàn toàn với Gemini API Key (AI Studio).", color = MaterialTheme.colorScheme.primary)
            }
        },
        confirmButton = {
            Button(onClick = onDismiss) { Text("Đã hiểu") }
        }
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SetupWizardScreen(
    viewModel: MainViewModel,
    onFinish: () -> Unit
) {
    val context = LocalContext.current
    val settings by viewModel.settings.collectAsState()
    val geminiResult by viewModel.geminiTestResult.collectAsState()
    val firestoreProbe by viewModel.firestoreProbeResult.collectAsState()
    val models by viewModel.availableModels.collectAsState()
    val isBusy by viewModel.isBusy.collectAsState()

    var step by remember { mutableIntStateOf(1) }
    val stepTitles = listOf(
        "1. Chào mừng",
        "2. Kiểm tra môi trường",
        "3. Gemini API (Tùy chọn)",
        "4. Firebase Spark (Tùy chọn)",
        "5. Quyền thông báo Zalo",
        "6. Hoàn tất"
    )

    var apiKey by remember { mutableStateOf("") }
    var showApiKey by remember { mutableStateOf(false) }
    var aiEnabled by remember(settings.aiEnabled) { mutableStateOf(settings.aiEnabled) }
    var model by remember(settings.geminiModel) { mutableStateOf(settings.geminiModel) }

    var fbEnabled by remember(settings.firebaseEnabled) { mutableStateOf(settings.firebaseEnabled) }
    var fbProjectId by remember(settings.firebaseProjectId) { mutableStateOf(settings.firebaseProjectId) }
    var fbWebKey by remember(settings.firebaseWebApiKey) { mutableStateOf(settings.firebaseWebApiKey) }
    var fbAppId by remember(settings.firebaseAppId) { mutableStateOf(settings.firebaseAppId) }
    var fbAuthDomain by remember(settings.firebaseAuthDomain) { mutableStateOf(settings.firebaseAuthDomain) }
    var fbEmail by remember(settings.firebaseEmail) { mutableStateOf(settings.firebaseEmail) }
    var fbPass by remember { mutableStateOf("") }
    var showSnippetDialog by remember { mutableStateOf(false) }
    var showGuideDialog by remember { mutableStateOf(false) }

    var permRefreshTick by remember { mutableIntStateOf(0) }
    val listenerGranted = remember(permRefreshTick, settings) { viewModel.isNotificationAccessGranted(context) }
    val ignoringBattery = remember(permRefreshTick, settings) { viewModel.isIgnoringBatteryOptimizations(context) }

    LaunchedEffect(Unit) {
        apiKey = viewModel.storage.getSecret("gemini_api_key")
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("Thiết lập nhanh V7.0", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                        Text(stepTitles[step - 1], style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                    }
                }
            )
        },
        bottomBar = {
            Surface(tonalElevation = 3.dp) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedButton(
                        enabled = step > 1,
                        onClick = { step -= 1 }
                    ) { Text("Quay lại") }

                    Text("Bước $step / 6", style = MaterialTheme.typography.labelMedium)

                    if (step < 6) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            if (step in listOf(3, 4)) {
                                TextButton(onClick = { step += 1 }) { Text("Bỏ qua") }
                            }
                            Button(onClick = { step += 1 }) { Text("Tiếp tục") }
                        }
                    } else {
                        Button(onClick = {
                            viewModel.completeOnboarding()
                            onFinish()
                        }) { Text("Bắt đầu sử dụng") }
                    }
                }
            }
        }
    ) { pad ->
        Column(
            modifier = Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            LinearProgressIndicator(progress = { step / 6f }, modifier = Modifier.fillMaxWidth())
            if (isBusy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())

            when (step) {
                1 -> {
                    Text("Chào mừng đến với Smart Voucher AI V7.0", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("• Hoạt động độc lập trên Android, không cần đăng nhập tài khoản Zalo hay Root máy.")
                            Text("• Bộ lọc Offline tiếng Việt miễn phí 100%, không bắt buộc Gemini AI hay Firebase.")
                            Text("• Không thu phí, không dùng Ollama/VPS/Emulator.")
                            Text("• Bạn có thể thiết lập ngay trong 6 bước hoặc bỏ qua để dùng ngay Chế độ Offline.")
                        }
                    }
                }

                2 -> {
                    Text("Kiểm tra môi trường Android", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("• Hệ điều hành: Android ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})")
                            Text("• Thiết bị: ${Build.MANUFACTURER} ${Build.MODEL}")
                            Text("• Lưu trữ cục bộ: Room SQLite + Android Keystore (AES-256) [Sẵn sàng]")
                            Text("• OCR ảnh: Google ML Kit tích hợp sẵn trong ứng dụng (Android không cần cài Tesseract).")
                            Text("• Quyền đọc thông báo Zalo: ${if (listenerGranted) "Đã cấp" else "Chưa cấp (sẽ mở ở Bước 5)"}")
                            Text("• Bỏ giới hạn pin nền: ${if (ignoringBattery) "Đã bật" else "Chưa bật (khuyến nghị ở Bước 5)"}")
                        }
                    }
                    OutlinedButton(onClick = { permRefreshTick += 1 }) { Text("Kiểm tra lại trạng thái") }
                }

                3 -> {
                    Text("Cấu hình Gemini API (Free Tier - Tùy chọn)", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Text(
                        "Nếu chưa có API Key, bạn có thể nhấn 'Bỏ qua' để chạy Bộ lọc Offline miễn phí.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
                    )
                    OutlinedButton(onClick = { openExternalBrowser(context, "https://aistudio.google.com/app/apikey") }) {
                        Text("Mở Google AI Studio lấy Key miễn phí")
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("Bật phân tích bổ sung Gemini AI")
                        Switch(checked = aiEnabled, onCheckedChange = { aiEnabled = it })
                    }
                    OutlinedTextField(
                        value = apiKey,
                        onValueChange = { apiKey = it },
                        label = { Text("Gemini API Key (từ Google AI Studio)") },
                        visualTransformation = if (showApiKey) VisualTransformation.None else PasswordVisualTransformation(),
                        trailingIcon = {
                            IconButton(onClick = { showApiKey = !showApiKey }) {
                                Icon(if (showApiKey) Icons.Default.VisibilityOff else Icons.Default.Visibility, contentDescription = "Hiện/Ẩn")
                            }
                        },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = model,
                        onValueChange = { model = it },
                        label = { Text("Mô hình Gemini") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    if (models.isNotEmpty()) {
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            models.take(3).forEach { m -> FilterChip(selected = model == m, onClick = { model = m }, label = { Text(m) }) }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { viewModel.testGeminiFull(apiKey, model) }, modifier = Modifier.weight(1f)) {
                            Text("Kiểm tra & Phân tích mẫu")
                        }
                        Button(onClick = { viewModel.saveGeminiConfig(apiKey, model, aiEnabled, settings.dailyAiLimit) }, modifier = Modifier.weight(1f)) {
                            Text("Lưu Gemini")
                        }
                    }
                    geminiResult?.let { res ->
                        Card(
                            colors = CardDefaults.cardColors(
                                containerColor = if (res.ok) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.errorContainer
                            )
                        ) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(res.message, fontWeight = FontWeight.SemiBold)
                                if (res.parsedJson.isNotBlank()) {
                                    Text("JSON mẫu (${res.latencyMs} ms):\n${res.parsedJson}", style = MaterialTheme.typography.bodySmall)
                                }
                            }
                        }
                    }
                }

                4 -> {
                    Text("Kết nối Firebase Spark (Tùy chọn)", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Text(
                        "Dùng để đồng bộ nhóm, nhu cầu và voucher giữa Android và Windows (0đ). Lưu ý: Firebase Web API Key KHÔNG phải Gemini API Key.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
                    )
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { showSnippetDialog = true }, modifier = Modifier.weight(1f)) { Text("Dán firebaseConfig") }
                        OutlinedButton(onClick = { showGuideDialog = true }, modifier = Modifier.weight(1f)) { Text("Hướng dẫn") }
                    }
                    OutlinedButton(onClick = { openExternalBrowser(context, "https://console.firebase.google.com/") }) {
                        Text("Mở Firebase Console")
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("Bật đồng bộ Firebase")
                        Switch(checked = fbEnabled, onCheckedChange = { fbEnabled = it })
                    }
                    OutlinedTextField(value = fbProjectId, onValueChange = { fbProjectId = it }, label = { Text("Firebase Project ID") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(value = fbWebKey, onValueChange = { fbWebKey = it }, label = { Text("Firebase Web API Key") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(value = fbAppId, onValueChange = { fbAppId = it }, label = { Text("Firebase App ID (tùy chọn)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(value = fbAuthDomain, onValueChange = { fbAuthDomain = it }, label = { Text("Auth Domain (tùy chọn)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            viewModel.saveFirebaseConfig(fbEnabled, settings.firebaseAutoSync, fbProjectId, fbWebKey, fbAppId, fbAuthDomain)
                        }, modifier = Modifier.weight(1f)) { Text("Lưu cấu hình") }
                        OutlinedButton(onClick = { viewModel.testFirestoreConnection() }, modifier = Modifier.weight(1f)) { Text("Kiểm tra Firestore") }
                    }
                    HorizontalDivider()
                    Text("Đăng nhập Firebase Email/Password (không lưu mật khẩu):", fontWeight = FontWeight.Medium)
                    OutlinedTextField(value = fbEmail, onValueChange = { fbEmail = it }, label = { Text("Email") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(value = fbPass, onValueChange = { fbPass = it }, label = { Text("Mật khẩu") }, visualTransformation = PasswordVisualTransformation(), singleLine = true, modifier = Modifier.fillMaxWidth())
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            viewModel.saveFirebaseConfig(true, settings.firebaseAutoSync, fbProjectId, fbWebKey, fbAppId, fbAuthDomain)
                            viewModel.signIn(fbEmail, fbPass) { fbPass = "" }
                        }, modifier = Modifier.weight(1f)) { Text("Đăng nhập") }
                        OutlinedButton(onClick = {
                            viewModel.saveFirebaseConfig(true, settings.firebaseAutoSync, fbProjectId, fbWebKey, fbAppId, fbAuthDomain)
                            viewModel.signUp(fbEmail, fbPass) { fbPass = "" }
                        }, modifier = Modifier.weight(1f)) { Text("Đăng ký") }
                    }
                    firestoreProbe?.let { probe ->
                        Card(
                            colors = CardDefaults.cardColors(
                                containerColor = if (probe.ok) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.errorContainer
                            )
                        ) {
                            Text("${probe.category}: ${probe.message}", modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }

                5 -> {
                    Text("Cấp quyền đọc thông báo Zalo", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("1. Notification Listener Service", fontWeight = FontWeight.SemiBold)
                            Text(if (listenerGranted) "Trạng thái: ĐÃ CẤP QUYỀN" else "Trạng thái: CHƯA CẤP QUYỀN")
                            Button(onClick = { context.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }) {
                                Text("Mở cài đặt quyền đọc thông báo")
                            }
                        }
                    }
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("2. Bỏ giới hạn pin để chạy nền ổn định", fontWeight = FontWeight.SemiBold)
                            Text(if (ignoringBattery) "Trạng thái: ĐÃ TẮT TỐI ƯU PIN" else "Khuyến nghị tắt giới hạn pin cho Smart Voucher AI.")
                            OutlinedButton(onClick = {
                                context.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                            }) { Text("Mở cài đặt pin") }
                        }
                    }
                    OutlinedButton(onClick = { permRefreshTick += 1 }) { Text("Kiểm tra lại quyền") }
                }

                6 -> {
                    Text("Hoàn tất thiết lập V7.0", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Chế độ hoạt động hiện tại: ${viewModel.operatingModeLabel(settings)}", fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                            Text("• Bộ lọc Offline tiếng Việt: Luôn sẵn sàng")
                            Text("• Quyền đọc thông báo Zalo: ${if (listenerGranted) "Đã cấp" else "Chưa cấp (có thể bật lại trong Cài đặt)"}")
                            Text("• Gemini AI: ${if (viewModel.storage.hasGeminiKey() && settings.aiEnabled) "Đã sẵn sàng (${settings.geminiModel})" else "Chưa bật (đang dùng Offline)"}")
                            Text("• Firebase Sync: ${if (settings.firebaseEnabled && settings.firebaseUid.isNotBlank()) "Đã kết nối (${settings.firebaseEmail})" else "Chưa bật (lưu cục bộ)"}")
                        }
                    }
                    Text("Nhấn 'Bắt đầu sử dụng' để vào Trang chủ và thêm nhóm Zalo theo dõi.", style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }

    if (showSnippetDialog) {
        FirebaseConfigSnippetDialog(
            viewModel = viewModel,
            onDismiss = { showSnippetDialog = false },
            onApply = { pid, key, appId, authDomain ->
                if (pid.isNotBlank()) fbProjectId = pid
                if (key.isNotBlank()) fbWebKey = key
                if (appId.isNotBlank()) fbAppId = appId
                if (authDomain.isNotBlank()) fbAuthDomain = authDomain
                fbEnabled = true
            }
        )
    }
    if (showGuideDialog) {
        FirebaseGuideDialog(onDismiss = { showGuideDialog = false })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SystemStatusScreen(viewModel: MainViewModel, nav: NavController, onBack: () -> Unit) {
    val context = LocalContext.current
    val settings by viewModel.settings.collectAsState()
    val groups by viewModel.groups.collectAsState()
    val prefs by viewModel.preferences.collectAsState()
    val vouchers by viewModel.vouchers.collectAsState()
    val usage by viewModel.todayUsage.collectAsState()
    val pending by viewModel.pendingSyncCount.collectAsState()
    val logs by viewModel.recentLogs.collectAsState()
    val diagnosticReport by viewModel.diagnosticReport.collectAsState()
    val isBusy by viewModel.isBusy.collectAsState()

    var showResetConfirm by remember { mutableStateOf(false) }

    LaunchedEffect(settings, vouchers, groups, pending) {
        viewModel.refreshDiagnosticReport(context)
    }

    val listenerOk = viewModel.isNotificationAccessGranted(context)
    val batteryOk = viewModel.isIgnoringBatteryOptimizations(context)

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Trạng thái hệ thống V7.0") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(
            modifier = Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            if (isBusy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())

            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Tổng quan ứng dụng", fontWeight = FontWeight.Bold)
                    Text("Phiên bản: 7.0.1 – Full Edition • Android ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})")
                    Text("Chế độ hoạt động: ${viewModel.operatingModeLabel(settings)}", color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Medium)
                    Text("Room SQLite: ${groups.size} nhóm • ${prefs.size} nhu cầu • ${vouchers.size} voucher")
                }
            }

            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Quyền & Bộ lọc Offline", fontWeight = FontWeight.Bold)
                    Text("NotificationListenerService: ${if (listenerOk) "Đã cấp" else "Chưa cấp"}")
                    Text("Bỏ tối ưu pin: ${if (batteryOk) "Đã bật" else "Chưa bật"}")
                    Text("OCR ảnh: Google ML Kit (On-device, không cần Tesseract)")
                }
            }

            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Gemini AI", fontWeight = FontWeight.Bold)
                    Text("Trạng thái: ${if (settings.aiEnabled && viewModel.storage.hasGeminiKey()) "Sẵn sàng" else "Chưa kích hoạt"} (${settings.geminiLastStatus})")
                    Text("Mô hình: ${settings.geminiModel} • Hôm nay: ${usage?.callCount ?: 0} / ${settings.dailyAiLimit}")
                    if (settings.geminiLastLatencyMs > 0) Text("Độ trễ gần nhất: ${settings.geminiLastLatencyMs} ms")
                    if (settings.geminiLastError.isNotBlank()) {
                        Text("Lỗi gần nhất: ${settings.geminiLastError}", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }

            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text("Firebase Spark & Đồng bộ", fontWeight = FontWeight.Bold)
                    Text("Dự án: ${settings.firebaseProjectId.ifBlank { "Chưa cấu hình" }}")
                    Text("Phiên: ${if (settings.firebaseUid.isNotBlank()) settings.firebaseEmail else "Chưa đăng nhập"}")
                    Text("Trạng thái: ${settings.firebaseLastStatus} • Hàng đợi: $pending • Lần cuối: ${settings.lastSyncAt.ifBlank { "—" }}")
                }
            }

            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { viewModel.refreshDiagnosticReport(context) }, modifier = Modifier.weight(1f)) { Text("Kiểm tra tất cả") }
                FilledTonalButton(onClick = { nav.navigate("onboarding") }, modifier = Modifier.weight(1f)) { Text("Mở Setup Wizard") }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { viewModel.testGeminiFull("", settings.geminiModel) }, modifier = Modifier.weight(1f)) { Text("Kiểm tra Gemini") }
                OutlinedButton(onClick = { viewModel.testFirestoreConnection() }, modifier = Modifier.weight(1f)) { Text("Kiểm tra Firebase") }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(
                    onClick = {
                        viewModel.refreshDiagnosticReport(context)
                        val cb = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        cb.setPrimaryClip(ClipData.newPlainText("SmartVoucherAI_Diagnostics", diagnosticReport))
                        Toast.makeText(context, "Đã sao chép báo cáo chẩn đoán (đã ẩn bí mật)", Toast.LENGTH_SHORT).show()
                    },
                    modifier = Modifier.weight(1f)
                ) { Text("Sao chép chẩn đoán") }
                OutlinedButton(
                    onClick = { showResetConfirm = true },
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                    modifier = Modifier.weight(1f)
                ) { Text("Khôi phục mặc định") }
            }

            if (logs.isNotEmpty()) {
                Text("Nhật ký gần đây (${logs.size}):", fontWeight = FontWeight.SemiBold)
                logs.take(5).forEach { log ->
                    Card(Modifier.fillMaxWidth()) {
                        Text(
                            "${log.createdAt.take(19)} [${log.level}] ${log.component}: ${log.message}",
                            modifier = Modifier.padding(10.dp),
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                }
            }
        }
    }

    if (showResetConfirm) {
        AlertDialog(
            onDismissRequest = { showResetConfirm = false },
            title = { Text("Khôi phục cấu hình mặc định") },
            text = { Text("Đưa các cài đặt về mặc định V7.0 (nhóm Zalo, nhu cầu và voucher đã lưu vẫn được giữ lại). Tiếp tục?") },
            confirmButton = {
                Button(onClick = {
                    showResetConfirm = false
                    viewModel.resetConfigDefaults()
                }) { Text("Khôi phục") }
            },
            dismissButton = {
                TextButton(onClick = { showResetConfirm = false }) { Text("Hủy") }
            }
        )
    }
}
