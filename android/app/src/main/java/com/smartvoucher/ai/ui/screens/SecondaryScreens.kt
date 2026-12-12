package com.smartvoucher.ai.ui.screens

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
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
import androidx.core.content.FileProvider
import androidx.navigation.NavController
import com.smartvoucher.ai.ui.viewmodel.MainViewModel
import java.io.File

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PreferencesScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val prefs by viewModel.preferences.collectAsState()
    var nlText by remember { mutableStateOf("") }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Nhu cầu mua sắm") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedTextField(
                value = nlText, onValueChange = { nlText = it },
                label = { Text("Nhập nhu cầu tự nhiên (VD: Giày sneaker dưới 1 triệu, dầu gội Clear dưới 150k)") },
                modifier = Modifier.fillMaxWidth()
            )
            Button(onClick = { viewModel.addNaturalPreference(nlText); nlText = "" }, modifier = Modifier.fillMaxWidth()) {
                Text("Phân tích & Thêm nhu cầu")
            }
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(prefs, key = { it.id }) { p ->
                    Card(Modifier.fillMaxWidth()) {
                        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(p.name, fontWeight = FontWeight.SemiBold)
                                Text(
                                    "${p.category} • Tối đa: ${formatVnd(p.maxPrice)} • Giảm >= ${p.minDiscountPercent ?: 0}%",
                                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
                                )
                            }
                            TextButton(onClick = { viewModel.deletePreference(p.id) }) { Text("Xóa") }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OcrScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val ocrText by viewModel.ocrText.collectAsState()
    val analysis by viewModel.ocrAnalysis.collectAsState()

    val pickLauncher = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri: Uri? ->
        if (uri != null) viewModel.runOcrOnUri(uri)
    }

    var cameraUri by remember { mutableStateOf<Uri?>(null) }
    val cameraLauncher = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        if (ok && cameraUri != null) viewModel.runOcrOnUri(cameraUri!!)
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("OCR Ảnh Voucher (ML Kit)") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { pickLauncher.launch("image/*") }, modifier = Modifier.weight(1f)) { Text("Chọn ảnh") }
                OutlinedButton(
                    onClick = {
                        val dir = File(context.cacheDir, "ocr").apply { mkdirs() }
                        val tmp = File(dir, "capture_${System.currentTimeMillis()}.jpg")
                        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", tmp)
                        cameraUri = uri
                        cameraLauncher.launch(uri)
                    },
                    modifier = Modifier.weight(1f)
                ) { Text("Chụp ảnh") }
            }
            OutlinedTextField(
                value = ocrText, onValueChange = { viewModel.updateOcrText(it) },
                label = { Text("Văn bản trích xuất") }, minLines = 5, modifier = Modifier.fillMaxWidth()
            )
            Button(onClick = { viewModel.analyzeOcrText(ocrText) }, modifier = Modifier.fillMaxWidth()) {
                Text("Phân tích & Lưu voucher")
            }
            analysis?.let { a ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("Kết quả (${a.analysisMethod})", fontWeight = FontWeight.Bold)
                        Text("Sản phẩm: ${a.productName ?: "—"}")
                        Text("Giá: ${formatVnd(a.salePrice)} | Giảm: ${a.discountPercent ?: 0}% | Mã: ${a.voucherCode ?: "—"}")
                        Text("Lý do: ${a.reason}", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StatsScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val vouchers by viewModel.vouchers.collectAsState()
    val notifs by viewModel.notifications.collectAsState()
    val byCat = vouchers.groupingBy { it.category }.eachCount()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Thống kê thực tế") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val processed = notifs.count { it.status == "PROCESSED" }
            val total = notifs.size
            Text("Tổng thông báo đã xử lý: $total (Khớp voucher: $processed)", fontWeight = FontWeight.SemiBold)
            Text("Phân bổ theo danh mục:", fontWeight = FontWeight.Medium)
            if (byCat.isEmpty()) {
                Text("Chưa có dữ liệu voucher.", color = MaterialTheme.colorScheme.secondary)
            } else {
                byCat.forEach { (cat, cnt) ->
                    Column {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Text(cat)
                            Text("$cnt")
                        }
                        LinearProgressIndicator(
                            progress = { cnt.toFloat() / maxOf(1, vouchers.size).toFloat() },
                            modifier = Modifier.fillMaxWidth().height(8.dp)
                        )
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GeminiSettingsScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val settings by viewModel.settings.collectAsState()
    val models by viewModel.availableModels.collectAsState()
    val usage by viewModel.todayUsage.collectAsState()
    val testResult by viewModel.geminiTestResult.collectAsState()
    val isBusy by viewModel.isBusy.collectAsState()

    var apiKey by remember { mutableStateOf("") }
    var showKey by remember { mutableStateOf(false) }
    var model by remember(settings.geminiModel) { mutableStateOf(settings.geminiModel) }
    var aiEnabled by remember(settings.aiEnabled) { mutableStateOf(settings.aiEnabled) }
    var limit by remember(settings.dailyAiLimit) { mutableStateOf(settings.dailyAiLimit.toFloat()) }

    LaunchedEffect(Unit) {
        apiKey = viewModel.storage.getSecret("gemini_api_key")
    }

    val usedToday = usage?.callCount ?: 0
    val remaining = (limit.toInt() - usedToday).coerceAtLeast(0)

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Cài đặt Gemini AI (V7.0)") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (isBusy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Text("API Key được mã hóa bằng Android Keystore, không đồng bộ lên Firebase.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
            OutlinedButton(onClick = { openExternalBrowser(context, "https://aistudio.google.com/app/apikey") }) {
                Text("Mở Google AI Studio lấy API Key miễn phí")
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Bật phân tích Gemini AI")
                Switch(checked = aiEnabled, onCheckedChange = { aiEnabled = it })
            }
            OutlinedTextField(
                value = apiKey, onValueChange = { apiKey = it },
                label = { Text("Gemini API Key (Free Tier)") },
                visualTransformation = if (showKey) VisualTransformation.None else PasswordVisualTransformation(),
                trailingIcon = {
                    IconButton(onClick = { showKey = !showKey }) {
                        Icon(if (showKey) Icons.Default.VisibilityOff else Icons.Default.Visibility, contentDescription = "Hiện/Ẩn")
                    }
                },
                singleLine = true, modifier = Modifier.fillMaxWidth()
            )
            OutlinedTextField(value = model, onValueChange = { model = it }, label = { Text("Mô hình Gemini") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            if (models.isNotEmpty()) {
                Text("Mô hình khả dụng từ tài khoản:", style = MaterialTheme.typography.labelMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    models.take(4).forEach { m -> FilterChip(selected = model == m, onClick = { model = m }, label = { Text(m) }) }
                }
            }
            Text("Giới hạn nội bộ ứng dụng/ngày: ${limit.toInt()} lượt (Đã dùng: $usedToday • Còn lại: $remaining)")
            Text("Lưu ý: Đây là mức bảo vệ nội bộ của Smart Voucher AI, tách biệt với hạn mức Google AI Studio Free Tier.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
            Slider(value = limit, onValueChange = { limit = it }, valueRange = 0f..100f)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { viewModel.loadGeminiModels(apiKey) }, modifier = Modifier.weight(1f)) { Text("Tải mô hình") }
                Button(onClick = { viewModel.testGeminiFull(apiKey, model) }, modifier = Modifier.weight(1f)) { Text("Kiểm tra & Phân tích mẫu") }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { viewModel.saveGeminiConfig(apiKey, model, aiEnabled, limit.toInt()) }, modifier = Modifier.weight(1f)) { Text("Lưu cài đặt") }
                OutlinedButton(
                    onClick = { apiKey = ""; viewModel.deleteGeminiKey() },
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                    modifier = Modifier.weight(1f)
                ) { Text("Xóa API Key") }
            }
            testResult?.let { res ->
                Card(
                    colors = CardDefaults.cardColors(
                        containerColor = if (res.ok) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.errorContainer
                    )
                ) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("${res.code}: ${res.message}", fontWeight = FontWeight.SemiBold)
                        if (res.parsedJson.isNotBlank()) {
                            Text("Kết quả mẫu (${res.latencyMs} ms):\n${res.parsedJson}", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SyncScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val settings by viewModel.settings.collectAsState()
    val pending by viewModel.pendingSyncCount.collectAsState()
    val probeResult by viewModel.firestoreProbeResult.collectAsState()
    val isBusy by viewModel.isBusy.collectAsState()

    var enabled by remember(settings.firebaseEnabled) { mutableStateOf(settings.firebaseEnabled) }
    var autoSync by remember(settings.firebaseAutoSync) { mutableStateOf(settings.firebaseAutoSync) }
    var projectId by remember(settings.firebaseProjectId) { mutableStateOf(settings.firebaseProjectId) }
    var webKey by remember(settings.firebaseWebApiKey) { mutableStateOf(settings.firebaseWebApiKey) }
    var appId by remember(settings.firebaseAppId) { mutableStateOf(settings.firebaseAppId) }
    var authDomain by remember(settings.firebaseAuthDomain) { mutableStateOf(settings.firebaseAuthDomain) }
    var deviceName by remember(settings.deviceName) { mutableStateOf(settings.deviceName) }

    var showSnippetDialog by remember { mutableStateOf(false) }
    var showGuideDialog by remember { mutableStateOf(false) }
    var validationBanner by remember { mutableStateOf("") }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Đồng bộ Firebase Spark (V7.0)") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (isBusy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Text(
                "Lưu ý: Firebase Web API Key lấy từ Project Settings -> Web App, hoàn toàn khác với Gemini API Key.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { showSnippetDialog = true }, modifier = Modifier.weight(1f)) { Text("Dán firebaseConfig") }
                OutlinedButton(onClick = { openExternalBrowser(context, "https://console.firebase.google.com/") }, modifier = Modifier.weight(1f)) { Text("Firebase Console") }
            }
            OutlinedButton(onClick = { showGuideDialog = true }, modifier = Modifier.fillMaxWidth()) { Text("Hướng dẫn thiết lập Spark (0đ)") }

            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Bật đồng bộ Firebase")
                Switch(checked = enabled, onCheckedChange = { enabled = it })
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Tự động đồng bộ nền (WorkManager)")
                Switch(checked = autoSync, onCheckedChange = { autoSync = it })
            }
            OutlinedTextField(value = projectId, onValueChange = { projectId = it }, label = { Text("Firebase Project ID") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = webKey, onValueChange = { webKey = it }, label = { Text("Firebase Web API Key") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = appId, onValueChange = { appId = it }, label = { Text("Firebase App ID (tùy chọn)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = authDomain, onValueChange = { authDomain = it }, label = { Text("Auth Domain (tùy chọn)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = deviceName, onValueChange = { deviceName = it }, label = { Text("Tên thiết bị") }, singleLine = true, modifier = Modifier.fillMaxWidth())

            Text("Hàng đợi Offline: $pending mục chờ đẩy • Trạng thái: ${settings.firebaseLastStatus}")
            Text("Lần đồng bộ cuối: ${settings.lastSyncAt.ifBlank { "Chưa đồng bộ" }}", style = MaterialTheme.typography.bodySmall)

            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = {
                    val (_, msg) = viewModel.validateFirebaseConfig(projectId, webKey, appId, authDomain)
                    validationBanner = msg
                }, modifier = Modifier.weight(1f)) { Text("Kiểm tra cấu hình") }
                OutlinedButton(onClick = {
                    viewModel.saveFirebaseConfig(enabled, autoSync, projectId, webKey, appId, authDomain, deviceName)
                    viewModel.testFirestoreConnection()
                }, modifier = Modifier.weight(1f)) { Text("Kiểm tra Firestore") }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { viewModel.saveFirebaseConfig(enabled, autoSync, projectId, webKey, appId, authDomain, deviceName) }, modifier = Modifier.weight(1f)) { Text("Lưu") }
                Button(onClick = { viewModel.saveFirebaseConfigAndSync(enabled, autoSync, projectId, webKey, appId, authDomain, deviceName) }, modifier = Modifier.weight(1f)) { Text("Đồng bộ ngay") }
            }
            OutlinedButton(
                onClick = {
                    projectId = ""; webKey = ""; appId = ""; authDomain = ""; enabled = false
                    viewModel.clearFirebaseLocalConfig()
                },
                colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                modifier = Modifier.fillMaxWidth()
            ) { Text("Xóa cấu hình Firebase cục bộ") }

            if (validationBanner.isNotBlank()) {
                Text(validationBanner, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
            }
            probeResult?.let { probe ->
                Card(
                    colors = CardDefaults.cardColors(
                        containerColor = if (probe.ok) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.errorContainer
                    )
                ) {
                    Text("${probe.category}: ${probe.message}", modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }

    if (showSnippetDialog) {
        FirebaseConfigSnippetDialog(
            viewModel = viewModel,
            onDismiss = { showSnippetDialog = false },
            onApply = { pid, key, aid, dom ->
                if (pid.isNotBlank()) projectId = pid
                if (key.isNotBlank()) webKey = key
                if (aid.isNotBlank()) appId = aid
                if (dom.isNotBlank()) authDomain = dom
                enabled = true
            }
        )
    }
    if (showGuideDialog) {
        FirebaseGuideDialog(onDismiss = { showGuideDialog = false })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PermissionsScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val listenerGranted = viewModel.isNotificationAccessGranted(context)
    val pm = context.getSystemService(PowerManager::class.java)
    val ignoringBattery = pm?.isIgnoringBatteryOptimizations(context.packageName) ?: false

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Quản lý quyền Android") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("1. Quyền đọc thông báo (Notification Listener)", fontWeight = FontWeight.SemiBold)
                    Text(if (listenerGranted) "Trạng thái: Đã cấp quyền" else "Trạng thái: Chưa cấp quyền")
                    Button(onClick = { context.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }) {
                        Text("Mở cài đặt quyền thông báo")
                    }
                }
            }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("2. Quyền hiển thị thông báo (Android 13+)", fontWeight = FontWeight.SemiBold)
                    Button(onClick = {
                        val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).apply {
                            putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
                        }
                        context.startActivity(intent)
                    }) { Text("Mở cài đặt thông báo ứng dụng") }
                }
            }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("3. Tối ưu pin & Chạy nền độc lập", fontWeight = FontWeight.SemiBold)
                    Text(if (ignoringBattery) "Đã tắt tối ưu pin cho Smart Voucher AI" else "Khuyến nghị bỏ giới hạn pin để đọc thông báo ổn định khi màn hình tắt.")
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                        OutlinedButton(onClick = {
                            context.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                        }) { Text("Mở cài đặt pin") }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AuthScreen(isRegister: Boolean, viewModel: MainViewModel, onDone: () -> Unit, onSwitchMode: () -> Unit) {
    var email by remember { mutableStateOf("") }
    var pass by remember { mutableStateOf("") }

    Scaffold(topBar = { TopAppBar(title = { Text(if (isRegister) "Đăng ký Firebase" else "Đăng nhập Firebase") }) }) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Email") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(
                value = pass, onValueChange = { pass = it },
                label = { Text("Mật khẩu") }, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth()
            )
            Button(
                onClick = { if (isRegister) viewModel.signUp(email, pass, onDone) else viewModel.signIn(email, pass, onDone) },
                modifier = Modifier.fillMaxWidth()
            ) { Text(if (isRegister) "Đăng ký" else "Đăng nhập") }
            if (!isRegister) {
                TextButton(onClick = { viewModel.resetPassword(email) }) { Text("Quên mật khẩu?") }
            }
            TextButton(onClick = onSwitchMode) {
                Text(if (isRegister) "Đã có tài khoản? Đăng nhập" else "Chưa có tài khoản? Đăng ký")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AccountScreen(viewModel: MainViewModel, nav: NavController, onBack: () -> Unit) {
    val settings by viewModel.settings.collectAsState()
    val devices by viewModel.devices.collectAsState()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Tài khoản & Thiết bị") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(
                if (settings.firebaseUid.isNotBlank()) "Đang đăng nhập: ${settings.firebaseEmail}" else "Chưa đăng nhập Firebase (đang chạy cục bộ)",
                fontWeight = FontWeight.SemiBold
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { nav.navigate("login") }) { Text("Đăng nhập / Đăng ký") }
                if (settings.firebaseUid.isNotBlank()) {
                    OutlinedButton(onClick = { viewModel.signOut() }) { Text("Đăng xuất") }
                }
            }
            OutlinedButton(onClick = { viewModel.loadDevices() }) { Text("Tải danh sách thiết bị") }
            devices.forEach { d ->
                Card(Modifier.fillMaxWidth()) {
                    Text("${d["deviceName"]} (${d["platform"]}) • ${d["lastSeenAt"]}", modifier = Modifier.padding(12.dp))
                }
            }
        }
    }
}

@Composable
fun SettingsHubScreen(viewModel: MainViewModel, nav: NavController) {
    val settings by viewModel.settings.collectAsState()
    var appEnabled by remember(settings.appEnabled) { mutableStateOf(settings.appEnabled) }
    var theme by remember(settings.themeMode) { mutableStateOf(settings.themeMode) }
    var sound by remember(settings.notifySound) { mutableStateOf(settings.notifySound) }
    var vibrate by remember(settings.notifyVibrate) { mutableStateOf(settings.notifyVibrate) }
    var dnd by remember(settings.dndEnabled) { mutableStateOf(settings.dndEnabled) }
    var dndStart by remember(settings.dndStart) { mutableStateOf(settings.dndStart) }
    var dndEnd by remember(settings.dndEnd) { mutableStateOf(settings.dndEnd) }
    var suppressZalo by remember(settings.suppressNativeZaloNotification) { mutableStateOf(settings.suppressNativeZaloNotification) }
    var blockSuspiciousLinks by remember(settings.securityBlockSuspiciousLinks) { mutableStateOf(settings.securityBlockSuspiciousLinks) }
    var showWipeConfirm by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Cài đặt & Điều hướng V7.0", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("gemini_settings") }, modifier = Modifier.weight(1f)) { Text("Gemini AI") }
            FilledTonalButton(onClick = { nav.navigate("sync_settings") }, modifier = Modifier.weight(1f)) { Text("Đồng bộ") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("permissions") }, modifier = Modifier.weight(1f)) { Text("Quyền") }
            FilledTonalButton(onClick = { nav.navigate("account") }, modifier = Modifier.weight(1f)) { Text("Tài khoản") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("preferences") }, modifier = Modifier.weight(1f)) { Text("Nhu cầu") }
            FilledTonalButton(onClick = { nav.navigate("ocr") }, modifier = Modifier.weight(1f)) { Text("OCR ảnh") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("price_tracker") }, modifier = Modifier.weight(1f)) { Text("Lịch sử giá") }
            FilledTonalButton(onClick = { nav.navigate("wishlist_budget") }, modifier = Modifier.weight(1f)) { Text("Wishlist/NS") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("ai_recommendations") }, modifier = Modifier.weight(1f)) { Text("AI Learning") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("assistant") }, modifier = Modifier.weight(1f)) { Text("Trợ lý AI") }
            FilledTonalButton(onClick = { nav.navigate("security_backup") }, modifier = Modifier.weight(1f)) { Text("Bảo mật/Backup") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { nav.navigate("updates") }, modifier = Modifier.weight(1f)) { Text("Cập nhật App") }
            FilledTonalButton(onClick = { nav.navigate("system_status") }, modifier = Modifier.weight(1f)) { Text("Hệ thống") }
        }
        FilledTonalButton(onClick = { nav.navigate("onboarding") }, modifier = Modifier.fillMaxWidth()) { Text("Chạy lại Setup Wizard 6 bước") }

        HorizontalDivider()
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Bật lọc thông báo Zalo")
            Switch(checked = appEnabled, onCheckedChange = { appEnabled = it })
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("system", "light", "dark").forEach { mode ->
                FilterChip(selected = theme == mode, onClick = { theme = mode }, label = { Text("Theme: $mode") })
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Âm thanh thông báo")
            Switch(checked = sound, onCheckedChange = { sound = it })
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Rung khi có voucher")
            Switch(checked = vibrate, onCheckedChange = { vibrate = it })
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Không làm phiền (DND)")
            Switch(checked = dnd, onCheckedChange = { dnd = it })
        }
        if (dnd) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(value = dndStart, onValueChange = { dndStart = it }, label = { Text("Từ") }, modifier = Modifier.weight(1f))
                OutlinedTextField(value = dndEnd, onValueChange = { dndEnd = it }, label = { Text("Đến") }, modifier = Modifier.weight(1f))
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Ẩn thông báo Zalo gốc sau khi đọc (chỉ nhóm theo dõi)", modifier = Modifier.weight(1f))
            Switch(checked = suppressZalo, onCheckedChange = { suppressZalo = it })
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Cảnh báo & chặn mở tự động link đáng ngờ", modifier = Modifier.weight(1f))
            Switch(checked = blockSuspiciousLinks, onCheckedChange = { blockSuspiciousLinks = it })
        }
        Button(
            onClick = {
                viewModel.updateGeneralSettings(
                    appEnabled, theme, sound, vibrate, dnd, dndStart, dndEnd, suppressZalo, blockSuspiciousLinks
                )
            },
            modifier = Modifier.fillMaxWidth()
        ) { Text("Lưu cài đặt") }
        Text(
            "Giới hạn Android: Để NotificationListenerService tiếp tục nhận thông báo từ nhóm săn sale, bạn không được tắt hoàn toàn quyền thông báo của Zalo trong hệ thống; thay vào đó hãy tắt chuông nhóm trong ứng dụng Zalo hoặc bật tùy chọn ẩn thông báo gốc ở trên.",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
        )
        OutlinedButton(
            onClick = { showWipeConfirm = true },
            colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
            modifier = Modifier.fillMaxWidth()
        ) { Text("Xóa toàn bộ dữ liệu cá nhân") }
    }

    if (showWipeConfirm) {
        AlertDialog(
            onDismissRequest = { showWipeConfirm = false },
            title = { Text("Xác nhận xóa dữ liệu") },
            text = { Text("Hành động này sẽ xóa toàn bộ nhóm, voucher, nhu cầu, nhật ký và khóa API đã lưu trên thiết bị. Bạn có chắc muốn tiếp tục?") },
            confirmButton = {
                Button(
                    onClick = {
                        showWipeConfirm = false
                        viewModel.wipeAllData()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                ) { Text("Xóa ngay") }
            },
            dismissButton = {
                TextButton(onClick = { showWipeConfirm = false }) { Text("Hủy") }
            }
        )
    }
}
