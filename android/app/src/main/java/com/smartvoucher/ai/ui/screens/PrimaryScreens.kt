package com.smartvoucher.ai.ui.screens

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.navigation.NavController
import com.smartvoucher.ai.data.local.VoucherEntity
import com.smartvoucher.ai.data.local.ZaloGroupEntity
import com.smartvoucher.ai.ui.theme.SemanticGreen
import com.smartvoucher.ai.ui.viewmodel.MainViewModel
import org.json.JSONArray
import java.time.LocalDate

fun formatVnd(amount: Long?): String = amount?.let { "%,d đ".format(it).replace(',', '.') } ?: "—"

private fun jsonArrayToCsv(raw: String?): String {
    if (raw.isNullOrBlank()) return ""
    return runCatching {
        val arr = JSONArray(raw)
        (0 until arr.length()).mapNotNull { arr.optString(it).takeIf(String::isNotBlank) }.joinToString(", ")
    }.getOrDefault("")
}

@Composable
fun SplashScreen() {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(Icons.Default.LocalOffer, contentDescription = null, modifier = Modifier.size(64.dp), tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.height(12.dp))
            Text("Smart Voucher AI", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text("V7.0 – Full Edition", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.secondary)
        }
    }
}

@Composable
fun OnboardingScreen(onContinue: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.Center
    ) {
        Text("Chào mừng đến với Smart Voucher AI V7.0", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(16.dp))
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("1. Hoạt động độc lập trên điện thoại Android ngay cả khi máy tính đã tắt.")
                Text("2. Không cần đăng nhập tài khoản Zalo, không Root máy, không cần VPS/Ollama.")
                Text("3. Chỉ đọc thông báo Zalo được hệ điều hành cung cấp cho các nhóm bạn cho phép.")
                Text("4. Chi phí 0đ/tháng với Bộ lọc Offline thông minh, Gemini Free Tier và Firebase Spark.")
            }
        }
        Spacer(Modifier.height(24.dp))
        Button(onClick = onContinue, modifier = Modifier.fillMaxWidth()) {
            Text("Bắt đầu thiết lập")
        }
    }
}

@Composable
fun HomeDashboardScreen(viewModel: MainViewModel, nav: NavController) {
    val context = LocalContext.current
    val settings by viewModel.settings.collectAsState()
    val groups by viewModel.groups.collectAsState()
    val vouchers by viewModel.vouchers.collectAsState()
    val favorites by viewModel.favorites.collectAsState()
    val favIds by viewModel.favoriteIds.collectAsState()
    val notifications by viewModel.notifications.collectAsState()
    val usage by viewModel.todayUsage.collectAsState()

    val listenerOk = remember(groups, settings) { viewModel.isNotificationAccessGranted(context) }
    val todayPrefix = LocalDate.now().toString()
    val vouchersToday = vouchers.count { it.receivedAt.startsWith(todayPrefix) }
    val processedCount = notifications.count { it.status == "PROCESSED" }
    val ignoredCount = notifications.count { it.status != "PROCESSED" }

    var sampleGroup by remember { mutableStateOf(groups.firstOrNull()?.zaloName ?: "") }
    var sampleMsg by remember { mutableStateOf("") }

    LazyColumn(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Text("Smart Voucher AI V7.0", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text("Tổng quan hoạt động thực tế trên Android", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
            Spacer(Modifier.height(6.dp))
            AssistChip(
                onClick = { nav.navigate("system_status") },
                label = { Text("Chế độ: ${viewModel.operatingModeLabel(settings)}") },
                leadingIcon = { Icon(Icons.Default.Bolt, contentDescription = null) }
            )
        }

        if (!listenerOk) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Chưa cấp quyền đọc thông báo Zalo", fontWeight = FontWeight.SemiBold)
                        Text("Ứng dụng cần quyền Notification Listener từ Android để tự động nhận thông báo nhóm săn sale.", style = MaterialTheme.typography.bodySmall)
                        Button(onClick = { nav.navigate("permissions") }) { Text("Mở quản lý quyền") }
                    }
                }
            }
        }

        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                StatCard("Nhóm theo dõi", "${groups.count { it.enabled }} / ${groups.size}", Modifier.weight(1f))
                StatCard("Voucher hôm nay", "$vouchersToday", Modifier.weight(1f))
            }
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                StatCard("Tổng voucher", "${vouchers.size}", Modifier.weight(1f))
                StatCard("Yêu thích", "${favorites.size}", Modifier.weight(1f))
            }
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                StatCard("Đã xử lý / Bỏ qua", "$processedCount / $ignoredCount", Modifier.weight(1f))
                StatCard("Gemini hôm nay", "${usage?.callCount ?: 0} / ${settings.dailyAiLimit}", Modifier.weight(1f))
            }
        }

        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilledTonalButton(onClick = { nav.navigate("preferences") }, modifier = Modifier.weight(1f)) { Text("Nhu cầu") }
                FilledTonalButton(onClick = { nav.navigate("ocr") }, modifier = Modifier.weight(1f)) { Text("OCR ảnh") }
                FilledTonalButton(onClick = { nav.navigate("stats") }, modifier = Modifier.weight(1f)) { Text("Thống kê") }
            }
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilledTonalButton(onClick = { nav.navigate("price_tracker") }, modifier = Modifier.weight(1f)) { Text("Lịch sử giá") }
                FilledTonalButton(onClick = { nav.navigate("wishlist_budget") }, modifier = Modifier.weight(1f)) { Text("Wishlist") }
                FilledTonalButton(onClick = { nav.navigate("assistant") }, modifier = Modifier.weight(1f)) { Text("Trợ lý AI") }
            }
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilledTonalButton(onClick = { nav.navigate("ai_recommendations") }, modifier = Modifier.weight(1f)) { Text("Gợi ý AI") }
                FilledTonalButton(onClick = { nav.navigate("security_backup") }, modifier = Modifier.weight(1f)) { Text("An toàn/Sao lưu") }
            }
        }

        item {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Kiểm thử nhanh với tin nhắn mẫu", fontWeight = FontWeight.SemiBold)
                    OutlinedTextField(
                        value = sampleGroup, onValueChange = { sampleGroup = it },
                        label = { Text("Tên nhóm Zalo đã thêm") }, singleLine = true, modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = sampleMsg, onValueChange = { sampleMsg = it },
                        label = { Text("Nội dung tin nhắn săn sale") }, modifier = Modifier.fillMaxWidth()
                    )
                    Button(onClick = { viewModel.runSampleTest(sampleGroup, sampleMsg) }) { Text("Chạy lọc mẫu") }
                }
            }
        }

        item { Text("Voucher mới nhất", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
        if (vouchers.isEmpty()) {
            item { Text("Chưa có voucher nào được lưu.", color = MaterialTheme.colorScheme.secondary) }
        } else {
            items(vouchers.take(5), key = { it.id }) { v ->
                VoucherRowCard(v, isFav = v.id in favIds, onClick = { nav.navigate("detail/${v.id}") }, onToggleFav = { viewModel.toggleFavorite(v.id) })
            }
        }
    }
}

@Composable
fun StatCard(label: String, value: String, modifier: Modifier = Modifier) {
    Card(modifier = modifier) {
        Column(Modifier.padding(14.dp)) {
            Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
            Spacer(Modifier.height(4.dp))
            Text(value, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
        }
    }
}

@Composable
fun VoucherListScreen(viewModel: MainViewModel, nav: NavController, favoritesOnly: Boolean) {
    val all by viewModel.vouchers.collectAsState()
    val favs by viewModel.favorites.collectAsState()
    val favIds by viewModel.favoriteIds.collectAsState()
    var query by remember { mutableStateOf("") }
    var selectedCategory by remember { mutableStateOf("Tất cả") }
    var sortByScore by remember { mutableStateOf(false) }

    val baseList = if (favoritesOnly) favs else all
    val filtered = remember(baseList, query, selectedCategory, sortByScore) {
        baseList.filter { v ->
            (selectedCategory == "Tất cả" || v.category == selectedCategory) &&
                (query.isBlank() ||
                    v.productName.contains(query, true) ||
                    (v.voucherCode?.contains(query, true) == true) ||
                    v.sourceGroupName.contains(query, true))
        }.let { list -> if (sortByScore) list.sortedByDescending { it.matchScore } else list }
    }

    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(if (favoritesOnly) "Voucher yêu thích" else "Danh sách voucher", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        OutlinedTextField(
            value = query, onValueChange = { query = it },
            label = { Text("Tìm sản phẩm, mã voucher, nhóm...") }, singleLine = true, modifier = Modifier.fillMaxWidth()
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = !sortByScore, onClick = { sortByScore = false }, label = { Text("Mới nhất") })
            FilterChip(selected = sortByScore, onClick = { sortByScore = true }, label = { Text("Độ phù hợp") })
            FilterChip(
                selected = selectedCategory != "Tất cả",
                onClick = {
                    val cats = listOf("Tất cả", "Giày dép", "Chăm sóc tóc", "Quần áo", "Khác")
                    selectedCategory = cats[(cats.indexOf(selectedCategory) + 1) % cats.size]
                },
                label = { Text("Danh mục: $selectedCategory") }
            )
        }
        if (filtered.isEmpty()) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text("Không có voucher nào phù hợp bộ lọc.", color = MaterialTheme.colorScheme.secondary)
            }
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(filtered, key = { it.id }) { v ->
                    VoucherRowCard(
                        v = v,
                        isFav = v.id in favIds,
                        onClick = { nav.navigate("detail/${v.id}") },
                        onToggleFav = { viewModel.toggleFavorite(v.id) }
                    )
                }
            }
        }
    }
}

@Composable
fun VoucherRowCard(v: VoucherEntity, isFav: Boolean, onClick: () -> Unit, onToggleFav: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable { onClick() }) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text(v.productName, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                IconButton(onClick = onToggleFav) {
                    Icon(
                        if (isFav) Icons.Default.Favorite else Icons.Default.FavoriteBorder,
                        contentDescription = "Yêu thích",
                        tint = if (isFav) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.secondary
                    )
                }
            }
            Text(
                "${formatVnd(v.salePrice)} ${v.discountPercent?.let { "(-$it%)" } ?: ""}  •  Mã: ${v.voucherCode ?: "—"}",
                color = SemanticGreen, fontWeight = FontWeight.Medium
            )
            Text(
                "${v.sourceGroupName}  •  ${v.category}  •  ${v.analysisMethod}",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VoucherDetailScreen(voucherId: String, viewModel: MainViewModel, onBack: () -> Unit) {
    val context = LocalContext.current
    val vouchers by viewModel.vouchers.collectAsState()
    val favIds by viewModel.favoriteIds.collectAsState()
    val settings by viewModel.settings.collectAsState()
    val v = vouchers.firstOrNull { it.id == voucherId }
    var pendingWarningReport by remember { mutableStateOf<com.smartvoucher.ai.domain.SecurityScanReport?>(null) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Chi tiết voucher") },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Quay lại") } }
            )
        }
    ) { pad ->
        if (v == null) {
            Box(Modifier.fillMaxSize().padding(pad), contentAlignment = Alignment.Center) { Text("Không tìm thấy voucher.") }
            return@Scaffold
        }
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(v.productName, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            Text("Nhóm: ${v.sourceGroupName} • Danh mục: ${v.category} • Sàn: ${v.platform ?: "Chưa rõ"}")
            Text("Giá gốc: ${formatVnd(v.originalPrice)}  |  Giá giảm: ${formatVnd(v.salePrice)}")
            Text("Giảm giá: ${v.discountPercent?.let { "$it%" } ?: "—"}  |  Mã: ${v.voucherCode ?: "Không có"}")
            Text("Điểm phù hợp: ${"%.2f".format(v.matchScore)} (${v.analysisMethod})")
            Text("Lý do: ${v.reason}", color = MaterialTheme.colorScheme.secondary)
            Card(Modifier.fillMaxWidth()) {
                Text(v.rawMessage, modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    enabled = !v.voucherCode.isNullOrBlank(),
                    onClick = {
                        val cb = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        cb.setPrimaryClip(ClipData.newPlainText("Voucher", v.voucherCode))
                        Toast.makeText(context, "Đã sao chép ${v.voucherCode}", Toast.LENGTH_SHORT).show()
                    },
                    modifier = Modifier.weight(1f)
                ) { Text("Sao chép mã") }
                OutlinedButton(
                    enabled = !v.productUrl.isNullOrBlank(),
                    onClick = {
                        val raw = v.productUrl?.trim().orEmpty()
                        val report = viewModel.evaluateUrlForOpen(raw)
                        if (settings.securityBlockSuspiciousLinks && report.blockedAutoOpen) {
                            pendingWarningReport = report
                        } else {
                            val normalized = if (raw.startsWith("http://", true) || raw.startsWith("https://", true)) raw else "https://$raw"
                            runCatching {
                                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(normalized)))
                            }.onFailure {
                                Toast.makeText(context, "Không mở được liên kết sản phẩm", Toast.LENGTH_SHORT).show()
                            }
                        }
                    },
                    modifier = Modifier.weight(1f)
                ) { Text("Mở link an toàn") }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { viewModel.toggleFavorite(v.id) }, modifier = Modifier.weight(1f)) {
                    Text(if (v.id in favIds) "Bỏ yêu thích" else "Lưu yêu thích")
                }

            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FilledTonalButton(onClick = { viewModel.recordVoucherFeedback(v, "PURCHASED") }, modifier = Modifier.weight(1f)) { Text("Đã mua") }
                OutlinedButton(onClick = { viewModel.recordVoucherFeedback(v, "NOT_INTERESTED") }, modifier = Modifier.weight(1f)) { Text("K.quan tâm") }
                OutlinedButton(
                    onClick = { viewModel.deleteVoucher(v.id); onBack() },
                    modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)
                ) { Text("Xóa") }
            }
        }
    }

    pendingWarningReport?.let { rep ->
        SafeLinkWarningDialog(
            report = rep,
            onDismiss = { pendingWarningReport = null },
            onConfirmOpen = {
                pendingWarningReport = null
                val raw = rep.targetUrl
                val normalized = if (raw.startsWith("http://", true) || raw.startsWith("https://", true)) raw else "https://$raw"
                runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(normalized))) }
            }
        )
    }
}

@Composable
fun GroupsScreen(viewModel: MainViewModel) {
    val groups by viewModel.groups.collectAsState()
    val discovered by viewModel.discoveredGroups.collectAsState()
    var search by remember { mutableStateOf("") }
    var showDialog by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<ZaloGroupEntity?>(null) }
    var presetName by remember { mutableStateOf("") }

    val filtered = groups.filter { search.isBlank() || it.zaloName.contains(search, true) || it.displayName.contains(search, true) }

    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Nhóm Zalo theo dõi", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Button(onClick = { editing = null; presetName = ""; showDialog = true }) { Text("Thêm nhóm") }
        }
        OutlinedTextField(value = search, onValueChange = { search = it }, label = { Text("Tìm nhóm...") }, singleLine = true, modifier = Modifier.fillMaxWidth())

        if (discovered.isNotEmpty()) {
            Text("Nhóm vừa phát hiện từ thông báo (chạm để thêm):", style = MaterialTheme.typography.labelMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                discovered.take(3).forEach { d ->
                    AssistChip(onClick = { editing = null; presetName = d.zaloName; showDialog = true }, label = { Text("+ ${d.zaloName}") })
                }
            }
        }

        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(filtered, key = { it.id }) { g ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(g.displayName, fontWeight = FontWeight.SemiBold)
                                Text(
                                    if (g.useGlobalPreferences) "Dùng nhu cầu chung" else "Riêng: ${g.customNeeds}",
                                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary
                                )
                            }
                            Switch(checked = g.enabled, onCheckedChange = { viewModel.toggleGroup(g) })
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            TextButton(onClick = { editing = g; presetName = ""; showDialog = true }) { Text("Sửa") }
                            TextButton(onClick = { viewModel.cloneGroup(g) }) { Text("Sao chép") }
                            TextButton(onClick = { viewModel.deleteGroup(g.id) }) { Text("Xóa", color = MaterialTheme.colorScheme.error) }
                        }
                    }
                }
            }
        }
    }

    if (showDialog) {
        GroupEditDialog(
            initial = editing,
            presetName = presetName,
            onDismiss = { showDialog = false },
            onSave = { zn, dn, en, ug, cn, pkw, ekw, prio ->
                viewModel.saveGroup(editing, zn, dn, en, ug, cn, pkw, ekw, prio)
                showDialog = false
            }
        )
    }
}

@Composable
private fun GroupEditDialog(
    initial: ZaloGroupEntity?,
    presetName: String,
    onDismiss: () -> Unit,
    onSave: (String, String, Boolean, Boolean, String, String, String, String) -> Unit
) {
    var zaloName by remember { mutableStateOf(initial?.zaloName ?: presetName) }
    var displayName by remember { mutableStateOf(initial?.displayName ?: presetName) }
    var enabled by remember { mutableStateOf(initial?.enabled ?: true) }
    var useGlobal by remember { mutableStateOf(initial?.useGlobalPreferences ?: true) }
    var customNeeds by remember { mutableStateOf(initial?.customNeeds ?: "") }
    var prioKws by remember { mutableStateOf(jsonArrayToCsv(initial?.priorityKeywordsJson)) }
    var exclKws by remember { mutableStateOf(jsonArrayToCsv(initial?.excludeKeywordsJson)) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (initial == null) "Thêm nhóm Zalo" else "Sửa nhóm Zalo") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(value = zaloName, onValueChange = { zaloName = it }, label = { Text("Tên chính xác trên thông báo Zalo") })
                OutlinedTextField(value = displayName, onValueChange = { displayName = it }, label = { Text("Tên hiển thị") })
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(checked = enabled, onCheckedChange = { enabled = it })
                    Text("Bật theo dõi")
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(checked = useGlobal, onCheckedChange = { useGlobal = it })
                    Text("Dùng nhu cầu mua sắm chung")
                }
                if (!useGlobal) {
                    OutlinedTextField(value = customNeeds, onValueChange = { customNeeds = it }, label = { Text("Nhu cầu riêng của nhóm") })
                }
                OutlinedTextField(value = prioKws, onValueChange = { prioKws = it }, label = { Text("Từ khóa ưu tiên (dấu phẩy)") })
                OutlinedTextField(value = exclKws, onValueChange = { exclKws = it }, label = { Text("Từ khóa loại trừ (dấu phẩy)") })
            }
        },
        confirmButton = {
            Button(onClick = { onSave(zaloName, displayName, enabled, useGlobal, customNeeds, prioKws, exclKws, "MEDIUM") }) {
                Text("Lưu")
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Hủy") } }
    )
}
