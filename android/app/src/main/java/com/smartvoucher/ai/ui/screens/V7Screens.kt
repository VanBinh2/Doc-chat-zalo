package com.smartvoucher.ai.ui.screens

import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.navigation.NavController
import com.smartvoucher.ai.domain.ProductPriceSummary
import com.smartvoucher.ai.domain.SecurityScanReport
import com.smartvoucher.ai.ui.theme.SemanticGreen
import com.smartvoucher.ai.ui.viewmodel.MainViewModel

@Composable
fun SafeLinkWarningDialog(
    report: SecurityScanReport,
    onDismiss: () -> Unit,
    onConfirmOpen: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(
                if (report.riskLevel == "HIGH") "Cảnh báo bảo mật: RỦI RO CAO" else "Cảnh báo liên kết (${report.riskLevel})",
                color = if (report.riskLevel == "HIGH") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.tertiary
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Tên miền: ${report.domain.ifBlank { "Không xác định" }}", fontWeight = FontWeight.SemiBold)
                Text("URL: ${report.targetUrl}", style = MaterialTheme.typography.bodySmall)
                report.flags.forEach { f ->
                    Text("• $f", style = MaterialTheme.typography.bodySmall)
                }
                Text(report.recommendations, fontWeight = FontWeight.Medium)
                Text(report.disclaimer, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.secondary)
            }
        },
        confirmButton = {
            if (report.riskLevel != "HIGH") {
                Button(onClick = onConfirmOpen) { Text("Vẫn mở trình duyệt") }
            }
        },
        dismissButton = {
            OutlinedButton(onClick = onDismiss) { Text("Đóng / An toàn") }
        }
    )
}

@Composable
fun PriceTrendCanvasChart(summary: ProductPriceSummary, modifier: Modifier = Modifier) {
    val pts = summary.historyPoints
    if (pts.isEmpty()) return
    val primary = MaterialTheme.colorScheme.primary
    val accent = SemanticGreen
    Card(modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Biểu đồ lịch sử giá (${pts.size} lần ghi nhận)", fontWeight = FontWeight.SemiBold)
            Canvas(modifier = Modifier.fillMaxWidth().height(130.dp)) {
                val minP = pts.minOf { it.salePrice }.toFloat()
                val maxP = pts.maxOf { it.salePrice }.toFloat()
                val span = (maxP - minP).coerceAtLeast(1f)
                val stepX = if (pts.size <= 1) size.width else size.width / (pts.size - 1).toFloat()
                val path = Path()
                pts.forEachIndexed { idx, p ->
                    val x = if (pts.size <= 1) size.width / 2f else idx * stepX
                    val y = size.height - 14f - ((p.salePrice.toFloat() - minP) / span) * (size.height - 28f)
                    if (idx == 0) path.moveTo(x, y) else path.lineTo(x, y)
                    drawCircle(
                        color = if (p.salePrice <= summary.minPrice) accent else primary,
                        radius = 7f,
                        center = Offset(x, y)
                    )
                }
                if (pts.size > 1) {
                    drawPath(path = path, color = primary, style = Stroke(width = 4f))
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("Thấp nhất: ${formatVnd(summary.minPrice)}", style = MaterialTheme.typography.bodySmall, color = SemanticGreen)
                Text("TB: ${formatVnd(summary.avgPrice)}", style = MaterialTheme.typography.bodySmall)
                Text("Cao nhất: ${formatVnd(summary.maxPrice)}", style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PriceTrackerScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val summaries by viewModel.priceSummaries.collectAsState()
    var selectedKey by remember { mutableStateOf<String?>(null) }
    val selected = summaries.firstOrNull { it.canonicalKey == selectedKey } ?: summaries.firstOrNull()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Price Tracker – Lịch sử giá") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        if (summaries.isEmpty()) {
            Box(Modifier.fillMaxSize().padding(pad).padding(20.dp), contentAlignment = Alignment.Center) {
                Text("Chưa có dữ liệu lịch sử giá. Khi nhận voucher có giá bán từ Zalo hoặc OCR, biểu đồ sẽ tự động cập nhật.", color = MaterialTheme.colorScheme.secondary)
            }
            return@Scaffold
        }
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(pad).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            selected?.let { cur ->
                item {
                    PriceTrendCanvasChart(cur)
                }
                if (cur.platformSummaries.isNotEmpty()) {
                    item {
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text("So sánh theo sàn: ${cur.displayName}", fontWeight = FontWeight.SemiBold)
                                cur.platformSummaries.forEach { ps ->
                                    Text("• ${ps.platform}: Tốt nhất ${formatVnd(ps.bestPrice)} (TB ${formatVnd(ps.avgPrice)}, ${ps.sampleCount} mẫu)", style = MaterialTheme.typography.bodySmall)
                                }
                            }
                        }
                    }
                }
            }
            item { Text("Sản phẩm đang theo dõi giá (${summaries.size}):", fontWeight = FontWeight.SemiBold) }
            items(summaries, key = { it.canonicalKey }) { item ->
                Card(
                    modifier = Modifier.fillMaxWidth().clickable { selectedKey = item.canonicalKey },
                    colors = CardDefaults.cardColors(
                        containerColor = if (selected?.canonicalKey == item.canonicalKey) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.surfaceVariant
                    )
                ) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(item.displayName, fontWeight = FontWeight.SemiBold)
                        Text(
                            "Mới nhất: ${formatVnd(item.latestPrice)} • Min: ${formatVnd(item.minPrice)} • TB: ${formatVnd(item.avgPrice)}",
                            style = MaterialTheme.typography.bodySmall
                        )
                        if (item.isRecordLow) {
                            Text("Đang ở mức giá THẤP KỶ LỤC!", style = MaterialTheme.typography.labelSmall, color = SemanticGreen, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WishlistAndBudgetScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val wishlist by viewModel.wishlistItems.collectAsState()
    val budgets by viewModel.budgets.collectAsState()
    var tabIndex by remember { mutableIntStateOf(0) }

    var prodName by remember { mutableStateOf("") }
    var brand by remember { mutableStateOf("") }
    var targetPrice by remember { mutableStateOf("") }
    var maxPrice by remember { mutableStateOf("") }
    var platform by remember { mutableStateOf("") }

    var budCategory by remember { mutableStateOf("Giày dép") }
    var budLimit by remember { mutableStateOf("") }
    var budSpent by remember { mutableStateOf("") }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Wishlist & Ngân sách") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            TabRow(selectedTabIndex = tabIndex) {
                Tab(selected = tabIndex == 0, onClick = { tabIndex = 0 }, text = { Text("Wishlist (${wishlist.size})") })
                Tab(selected = tabIndex == 1, onClick = { tabIndex = 1 }, text = { Text("Ngân sách (${budgets.size})") })
            }
            if (tabIndex == 0) {
                OutlinedTextField(value = prodName, onValueChange = { prodName = it }, label = { Text("Tên sản phẩm theo dõi giá") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = brand, onValueChange = { brand = it }, label = { Text("Thương hiệu") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = platform, onValueChange = { platform = it }, label = { Text("Sàn ưu tiên") }, singleLine = true, modifier = Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = targetPrice, onValueChange = { targetPrice = it }, label = { Text("Giá mục tiêu (đ)") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = maxPrice, onValueChange = { maxPrice = it }, label = { Text("Giá trần (đ)") }, singleLine = true, modifier = Modifier.weight(1f))
                }
                Button(
                    onClick = {
                        viewModel.addWishlistItem(prodName, brand, "Khác", targetPrice, maxPrice, platform, "")
                        prodName = ""; brand = ""; targetPrice = ""; maxPrice = ""; platform = ""
                    },
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Thêm vào Wishlist") }
                LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(wishlist, key = { it.id }) { w ->
                        Card(Modifier.fillMaxWidth()) {
                            Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(w.productName, fontWeight = FontWeight.SemiBold)
                                    Text("Mục tiêu: ${formatVnd(w.targetPrice)} • Trần: ${formatVnd(w.maxPrice)} • Sàn: ${w.preferredPlatform ?: "Mọi sàn"}", style = MaterialTheme.typography.bodySmall)
                                    w.lastMatchedPrice?.let {
                                        Text("Vừa khớp: ${formatVnd(it)} (${w.lastMatchedAt?.take(16)})", color = SemanticGreen, style = MaterialTheme.typography.labelSmall)
                                    }
                                }
                                TextButton(onClick = { viewModel.deleteWishlistItem(w.id) }) { Text("Xóa", color = MaterialTheme.colorScheme.error) }
                            }
                        }
                    }
                }
            } else {
                OutlinedTextField(value = budCategory, onValueChange = { budCategory = it }, label = { Text("Danh mục (VD: Giày dép, Tổng hợp)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = budLimit, onValueChange = { budLimit = it }, label = { Text("Hạn mức tháng (đ)") }, singleLine = true, modifier = Modifier.weight(1f))
                    OutlinedTextField(value = budSpent, onValueChange = { budSpent = it }, label = { Text("Đã chi (đ, tùy chọn)") }, singleLine = true, modifier = Modifier.weight(1f))
                }
                Button(
                    onClick = { viewModel.upsertBudget(budCategory, budLimit, budSpent); budLimit = ""; budSpent = "" },
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Lưu hạn mức tháng") }
                LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(budgets, key = { it.id }) { b ->
                        val ratio = if (b.monthlyLimit > 0) (b.spentEstimate.toFloat() / b.monthlyLimit.toFloat()).coerceIn(0f, 1.2f) else 0f
                        val over = b.monthlyLimit > 0 && b.spentEstimate > b.monthlyLimit
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text("${b.category} (${b.periodMonth})", fontWeight = FontWeight.SemiBold)
                                    TextButton(onClick = { viewModel.deleteBudget(b.id) }) { Text("Xóa") }
                                }
                                Text(
                                    "Đã chi: ${formatVnd(b.spentEstimate)} / ${formatVnd(b.monthlyLimit)} (${(ratio * 100).toInt()}%)",
                                    color = if (over) MaterialTheme.colorScheme.error else Color.Unspecified
                                )
                                LinearProgressIndicator(
                                    progress = { ratio.coerceIn(0f, 1f) },
                                    modifier = Modifier.fillMaxWidth().height(8.dp)
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RemindersScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val reminders by viewModel.reminders.collectAsState()
    var title by remember { mutableStateOf("Săn Flash Sale Zalo") }
    var message by remember { mutableStateOf("") }
    var selectedMins by remember { mutableIntStateOf(15) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Nhắc nhở Flash Sale") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(
                "Lưu ý Android: Nhắc nhở chạy qua WorkManager nên có thể sai lệch vài phút khi máy bật tiết kiệm pin sâu (Doze Mode).",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
            )
            OutlinedTextField(value = title, onValueChange = { title = it }, label = { Text("Tiêu đề nhắc nhở") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = message, onValueChange = { message = it }, label = { Text("Nội dung / Mã voucher") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf(5, 15, 30, 60, 1440).forEach { m ->
                    val lbl = if (m == 1440) "1 ngày" else "${m}p"
                    FilterChip(selected = selectedMins == m, onClick = { selectedMins = m }, label = { Text(lbl) })
                }
            }
            Button(
                onClick = { viewModel.createReminder(title, message, selectedMins); message = "" },
                modifier = Modifier.fillMaxWidth()
            ) { Text("Hẹn nhắc nhở") }
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(reminders, key = { it.id }) { r ->
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("${r.title} [${r.status}]", fontWeight = FontWeight.SemiBold)
                            Text("Thời điểm: ${r.triggerAt.take(16).replace('T', ' ')} • Trước ${r.leadMinutes}p", style = MaterialTheme.typography.bodySmall)
                            if (r.message.isNotBlank()) Text(r.message, style = MaterialTheme.typography.bodySmall)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                if (r.status == "PENDING") {
                                    TextButton(onClick = { viewModel.cancelReminder(r.id) }) { Text("Hủy lịch") }
                                }
                                TextButton(onClick = { viewModel.deleteReminder(r.id) }) { Text("Xóa", color = MaterialTheme.colorScheme.error) }
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RecommendationsAndAiLearningScreen(viewModel: MainViewModel, nav: NavController, onBack: () -> Unit) {
    val recs by viewModel.recommendations.collectAsState()
    val settings by viewModel.settings.collectAsState()
    val events by viewModel.aiLearningEvents.collectAsState()

    var enabled by remember(settings.aiLearningEnabled) { mutableStateOf(settings.aiLearningEnabled) }
    var wBrand by remember(settings.weightBrand) { mutableFloatStateOf(settings.weightBrand.toFloat()) }
    var wCat by remember(settings.weightCategory) { mutableFloatStateOf(settings.weightCategory.toFloat()) }
    var wPrice by remember(settings.weightPrice) { mutableFloatStateOf(settings.weightPrice.toFloat()) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Gợi ý cá nhân hóa & AI Learning") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(pad).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Text("Bật AI Learning từ phản hồi (${events.size} sự kiện)", fontWeight = FontWeight.SemiBold)
                            Switch(checked = enabled, onCheckedChange = { enabled = it })
                        }
                        Text("Trọng số thương hiệu: ${"%.2f".format(wBrand)} | Danh mục: ${"%.2f".format(wCat)} | Giá: ${"%.2f".format(wPrice)}", style = MaterialTheme.typography.bodySmall)
                        Slider(value = wBrand, onValueChange = { wBrand = it }, valueRange = 0f..1f)
                        Slider(value = wCat, onValueChange = { wCat = it }, valueRange = 0f..1f)
                        Slider(value = wPrice, onValueChange = { wPrice = it }, valueRange = 0f..1f)
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = { viewModel.saveAiLearningSettings(enabled, wBrand.toDouble(), wCat.toDouble(), wPrice.toDouble(), settings.weightFeedback) },
                                modifier = Modifier.weight(1f)
                            ) { Text("Lưu trọng số") }
                            OutlinedButton(
                                onClick = { viewModel.clearAiLearningHistory() },
                                modifier = Modifier.weight(1f)
                            ) { Text("Xóa lịch sử học") }
                        }
                    }
                }
            }
            item { Text("Top voucher đề xuất cho bạn:", fontWeight = FontWeight.SemiBold) }
            items(recs.take(15), key = { it.voucher.id }) { item ->
                Card(Modifier.fillMaxWidth().clickable { nav.navigate("detail/${item.voucher.id}") }) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(item.voucher.productName, fontWeight = FontWeight.SemiBold)
                        Text("Giá: ${formatVnd(item.voucher.salePrice)} • Điểm gợi ý: ${"%.2f".format(item.score)}", color = SemanticGreen)
                        Text("Lý do: ${item.reasons.joinToString("; ")}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ShoppingAssistantScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val messages by viewModel.assistantMessages.collectAsState()
    val isBusy by viewModel.isBusy.collectAsState()
    var input by remember { mutableStateOf("") }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Trợ lý Mua sắm AI") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } },
                actions = {
                    TextButton(onClick = { viewModel.clearAssistantHistory() }) { Text("Xóa chat") }
                }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (isBusy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Text("Chỉ trả lời dựa trên dữ liệu Voucher, Price Tracker, Wishlist và Ngân sách thật trên máy; dùng chung quota Gemini Free Tier.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                AssistChip(onClick = { viewModel.askShoppingAssistant("Deal nào đáng mua nhất hôm nay?") }, label = { Text("Deal đáng mua?") })
                AssistChip(onClick = { viewModel.askShoppingAssistant("Kiểm tra ngân sách tháng và wishlist") }, label = { Text("Ngân sách & Wishlist") })
            }
            LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(messages) { (q, mode, ans) ->
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text("Bạn: $q", fontWeight = FontWeight.SemiBold)
                            Text("Nguồn: $mode", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                            Text(ans, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(
                    value = input, onValueChange = { input = it },
                    label = { Text("Hỏi về giá, mã giảm, ngân sách...") },
                    modifier = Modifier.weight(1f)
                )
                Button(onClick = { viewModel.askShoppingAssistant(input); input = "" }) { Text("Hỏi") }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SecurityAndBackupScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val scans by viewModel.securityScans.collectAsState()
    val latest by viewModel.latestScanReport.collectAsState()
    var urlInput by remember { mutableStateOf("") }

    val exportJsonLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri: Uri? ->
        if (uri != null) viewModel.exportBackupJsonToUri(uri)
    }
    val importJsonLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri != null) viewModel.importBackupJsonFromUri(uri)
    }
    val exportCsvLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri: Uri? ->
        if (uri != null) viewModel.exportVouchersCsvToUri(uri)
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Quét bảo mật link & Sao lưu V7") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Kiểm tra an toàn liên kết (Heuristic cục bộ)", fontWeight = FontWeight.Bold)
            OutlinedTextField(value = urlInput, onValueChange = { urlInput = it }, label = { Text("Dán URL cần kiểm tra...") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Button(onClick = { viewModel.scanUrlSecurity(urlInput) }, modifier = Modifier.fillMaxWidth()) { Text("Quét liên kết ngay") }
            latest?.let { r ->
                Card(
                    colors = CardDefaults.cardColors(
                        containerColor = if (r.riskLevel == "SAFE") MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.errorContainer
                    )
                ) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("Mức độ: ${r.riskLevel} • Miền: ${r.domain.ifBlank { "—" }}", fontWeight = FontWeight.Bold)
                        r.flags.forEach { Text("• $it", style = MaterialTheme.typography.bodySmall) }
                        Text(r.recommendations, style = MaterialTheme.typography.bodySmall)
                        Text(r.disclaimer, style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
            HorizontalDivider()
            Text("Sao lưu & Xuất/Nhập dữ liệu (không chứa API Key)", fontWeight = FontWeight.Bold)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { exportJsonLauncher.launch("smart_voucher_v7_backup.json") }, modifier = Modifier.weight(1f)) { Text("Xuất JSON") }
                OutlinedButton(onClick = { importJsonLauncher.launch(arrayOf("application/json", "*/*")) }, modifier = Modifier.weight(1f)) { Text("Khôi phục JSON") }
            }
            OutlinedButton(onClick = { exportCsvLauncher.launch("smart_voucher_v7_vouchers.csv") }, modifier = Modifier.fillMaxWidth()) {
                Text("Xuất danh sách Voucher (CSV)")
            }
            HorizontalDivider()
            Text("Lịch sử quét gần đây (${scans.size}):", fontWeight = FontWeight.SemiBold)
            scans.take(8).forEach { s ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(10.dp)) {
                        Text("[${s.riskLevel}] ${s.domain.ifBlank { s.targetUrl }}", fontWeight = FontWeight.Medium)
                        Text(s.recommendations, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun UpdateManagerScreen(viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val info by viewModel.updateReleaseInfo.collectAsState()
    val verifiedFile by viewModel.verifiedApkFile.collectAsState()
    val isBusy by viewModel.isBusy.collectAsState()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Kiểm tra cập nhật GitHub") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }
            )
        }
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (isBusy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Text("Phiên bản hiện tại: 7.0.1 • Kho: VanBinh2/Doc-chat-zalo", fontWeight = FontWeight.SemiBold)
            Button(onClick = { viewModel.checkGitHubUpdate() }, modifier = Modifier.fillMaxWidth()) {
                Text("Kiểm tra bản phát hành mới")
            }
            info?.let { rel ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(rel.releaseName, fontWeight = FontWeight.Bold)
                        Text("Bản mới nhất: ${rel.latestVersion} • Trạng thái: ${if (rel.hasUpdate) "Có bản mới" else "Đã mới nhất"}")
                        Text("SHA-256 kỳ vọng: ${rel.expectedSha256 ?: "Chưa đính kèm (sẽ chặn cài đặt tự động)"}", style = MaterialTheme.typography.bodySmall)
                        Text(rel.changelog.take(400), style = MaterialTheme.typography.bodySmall)
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(onClick = { openExternalBrowser(context, rel.releaseUrl) }, modifier = Modifier.weight(1f)) {
                                Text("Mở GitHub")
                            }
                            if (rel.apkAssetUrl != null) {
                                Button(onClick = { viewModel.downloadAndVerifyUpdateApk(rel) }, modifier = Modifier.weight(1f)) {
                                    Text("Tải & Kiểm SHA-256")
                                }
                            }
                        }
                    }
                }
            }
            verifiedFile?.let { file ->
                Button(
                    onClick = {
                        runCatching {
                            val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
                            val intent = Intent(Intent.ACTION_VIEW).apply {
                                setDataAndType(uri, "application/vnd.android.package-archive")
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            context.startActivity(intent)
                        }.onFailure {
                            Toast.makeText(context, "Không mở được trình cài đặt APK: ${it.message}", Toast.LENGTH_SHORT).show()
                        }
                    },
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Cài đặt APK đã xác minh (${file.name})") }
            }
        }
    }
}
