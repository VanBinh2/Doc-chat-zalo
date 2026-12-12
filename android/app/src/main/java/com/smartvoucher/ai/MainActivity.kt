package com.smartvoucher.ai

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.smartvoucher.ai.ui.screens.*
import com.smartvoucher.ai.ui.theme.SmartVoucherTheme
import com.smartvoucher.ai.ui.viewmodel.MainViewModel
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    private val viewModel: MainViewModel by viewModels()

    private val notifPermLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        val sharedImageUri = extractSharedImageUri(intent)
        if (sharedImageUri != null) {
            viewModel.runOcrOnUri(sharedImageUri)
        }
        val initialVoucherId = intent?.getStringExtra("voucher_id")

        setContent {
            val settings by viewModel.settings.collectAsState()
            val banner by viewModel.statusBanner.collectAsState()
            val snackbarHostState = remember { SnackbarHostState() }

            LaunchedEffect(banner) {
                banner?.let {
                    snackbarHostState.showSnackbar(it)
                    viewModel.clearBanner()
                }
            }

            SmartVoucherTheme(themeMode = settings.themeMode) {
                val navController = rememberNavController()
                val backStack by navController.currentBackStackEntryAsState()
                val currentRoute = backStack?.destination?.route ?: "splash"

                LaunchedEffect(sharedImageUri, initialVoucherId) {
                    if (sharedImageUri != null) {
                        navController.navigate("ocr") { launchSingleTop = true }
                    } else if (!initialVoucherId.isNullOrBlank()) {
                        navController.navigate("detail/$initialVoucherId") { launchSingleTop = true }
                    }
                }

                val bottomNavRoutes = setOf("home", "vouchers", "groups", "favorites", "settings_hub")

                Scaffold(
                    snackbarHost = { SnackbarHost(snackbarHostState) },
                    bottomBar = {
                        if (currentRoute in bottomNavRoutes) {
                            NavigationBar {
                                val items = listOf(
                                    Triple("home", "Trang chủ", Icons.Default.Home),
                                    Triple("vouchers", "Voucher", Icons.Default.LocalOffer),
                                    Triple("groups", "Nhóm Zalo", Icons.Default.Group),
                                    Triple("favorites", "Yêu thích", Icons.Default.Favorite),
                                    Triple("settings_hub", "Cài đặt", Icons.Default.Settings)
                                )
                                for ((route, label, icon) in items) {
                                    NavigationBarItem(
                                        selected = currentRoute == route,
                                        onClick = {
                                            navController.navigate(route) {
                                                popUpTo("home") { saveState = true }
                                                launchSingleTop = true
                                                restoreState = true
                                            }
                                        },
                                        icon = { Icon(icon, contentDescription = label) },
                                        label = { Text(label, maxLines = 1) }
                                    )
                                }
                            }
                        }
                    }
                ) { innerPadding ->
                    NavHost(
                        navController = navController,
                        startDestination = "splash",
                        modifier = Modifier.padding(innerPadding)
                    ) {
                        // 1. Splash Screen
                        composable("splash") {
                            LaunchedEffect(Unit) {
                                delay(450)
                                val next = if (settings.onboardingCompleted) "home" else "onboarding"
                                navController.navigate(next) { popUpTo("splash") { inclusive = true } }
                            }
                            SplashScreen()
                        }
                        // 2. Onboarding / Setup Wizard 6 bước V6.1
                        composable("onboarding") {
                            SetupWizardScreen(
                                viewModel = viewModel,
                                onFinish = {
                                    navController.navigate("home") { popUpTo("onboarding") { inclusive = true } }
                                }
                            )
                        }
                        // 3. Đăng nhập & 4. Đăng ký
                        composable("login") {
                            AuthScreen(
                                isRegister = false,
                                viewModel = viewModel,
                                onDone = { navController.popBackStack() },
                                onSwitchMode = { navController.navigate("register") }
                            )
                        }
                        composable("register") {
                            AuthScreen(
                                isRegister = true,
                                viewModel = viewModel,
                                onDone = { navController.popBackStack("home", inclusive = false) },
                                onSwitchMode = { navController.popBackStack() }
                            )
                        }
                        // 5. Trang chủ
                        composable("home") { HomeDashboardScreen(viewModel, navController) }
                        // 6. Danh sách voucher
                        composable("vouchers") { VoucherListScreen(viewModel, navController, favoritesOnly = false) }
                        // 7. Chi tiết voucher
                        composable("detail/{voucherId}") { entry ->
                            val vid = entry.arguments?.getString("voucherId").orEmpty()
                            VoucherDetailScreen(vid, viewModel, onBack = { navController.popBackStack() })
                        }
                        // 8. Quản lý nhóm
                        composable("groups") { GroupsScreen(viewModel) }
                        // 9. Nhu cầu mua sắm
                        composable("preferences") { PreferencesScreen(viewModel, onBack = { navController.popBackStack() }) }
                        // 10. OCR hình ảnh
                        composable("ocr") { OcrScreen(viewModel, onBack = { navController.popBackStack() }) }
                        // 11. Yêu thích
                        composable("favorites") { VoucherListScreen(viewModel, navController, favoritesOnly = true) }
                        // 12. Thống kê
                        composable("stats") { StatsScreen(viewModel, onBack = { navController.popBackStack() }) }
                        // 13. Cài đặt Gemini
                        composable("gemini_settings") { GeminiSettingsScreen(viewModel, onBack = { navController.popBackStack() }) }
                        // 14. Đồng bộ
                        composable("sync_settings") { SyncScreen(viewModel, onBack = { navController.popBackStack() }) }
                        // 15. Quản lý quyền
                        composable("permissions") { PermissionsScreen(viewModel, onBack = { navController.popBackStack() }) }
                        // 16. Tài khoản, Trung tâm cài đặt & Trạng thái hệ thống
                        composable("account") { AccountScreen(viewModel, navController, onBack = { navController.popBackStack() }) }
                        composable("settings_hub") { SettingsHubScreen(viewModel, navController) }
                        composable("system_status") { SystemStatusScreen(viewModel, navController, onBack = { navController.popBackStack() }) }
                        // 17-22. Các phân hệ V7.0 Full Edition
                        composable("price_tracker") { PriceTrackerScreen(viewModel, onBack = { navController.popBackStack() }) }
                        composable("wishlist_budget") { WishlistAndBudgetScreen(viewModel, onBack = { navController.popBackStack() }) }
                        composable("reminders") { RemindersScreen(viewModel, onBack = { navController.popBackStack() }) }
                        composable("ai_recommendations") { RecommendationsAndAiLearningScreen(viewModel, navController, onBack = { navController.popBackStack() }) }
                        composable("assistant") { ShoppingAssistantScreen(viewModel, onBack = { navController.popBackStack() }) }
                        composable("security_backup") { SecurityAndBackupScreen(viewModel, onBack = { navController.popBackStack() }) }
                        composable("updates") { UpdateManagerScreen(viewModel, onBack = { navController.popBackStack() }) }
                    }
                }
            }
        }
    }

    private fun extractSharedImageUri(intent: Intent?): Uri? {
        if (intent?.action == Intent.ACTION_SEND && intent.type?.startsWith("image/") == true) {
            return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
            } else {
                @Suppress("DEPRECATION")
                intent.getParcelableExtra(Intent.EXTRA_STREAM)
            }
        }
        return null
    }
}
