# MA TRẬN TÍNH NĂNG – SMART VOUCHER AI V7.0 FULL EDITION (26 HẠNG MỤC)

| # | Tính năng / Mô-đun | Windows Desktop (Python 3.12 + PySide6) | Android Native (Kotlin + Compose) | Trạng thái |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Đọc thông báo Zalo nền | `app/services/windows_listener.py` (WinRT + MSIX) | `service/ZaloNotificationListener.kt` (`NotificationListenerService`) | Hoàn thiện |
| 2 | Quản lý nhóm Zalo & phát hiện nhóm mới | `GroupRepository` + UI Tab Nhóm | `GroupDao` + `PrimaryScreens.kt` | Hoàn thiện |
| 3 | Quản lý nhu cầu mua sắm tự nhiên | `parse_natural_preference` + `PreferenceRepository` | `TextAndFilterEngine.parseNaturalPreference` + `PreferenceDao` | Hoàn thiện |
| 4 | Bộ lọc Offline (VN không dấu, đồng nghĩa, Regex, Fuzzy) | `OfflineFilterService` | `TextAndFilterEngine.analyzeOffline` | Hoàn thiện |
| 5 | Gemini AI Free Tier & API Key Manager | `GeminiService` + `threading.Lock` | `GeminiClient` + `Mutex` | Hoàn thiện |
| 6 | Cache AI & quản lý hạn mức ngày | `ai_usage` + `ai_cache` + `Retry-After` | `UsageDao` + `AiUsageEntity` / `AiCacheEntity` | Hoàn thiện |
| 7 | Firebase Authentication & không lưu mật khẩu | `FirebaseService` (chỉ token) | `FirebaseSyncClient` (chỉ session/token) | Hoàn thiện |
| 8 | Cloud Firestore & Hàng đợi Offline retry giới hạn | `FirebaseService.flush_sync_queue` (`MAX_QUEUE_RETRIES=5`) | `FirebaseSyncClient` + `SyncQueueDao` + `SyncWorker` | Hoàn thiện |
| 9 | Đồng bộ Tombstone hai chiều chống hồi sinh | `TombstoneRepository` + `FirebaseService._sync_tombstones` | `TombstoneDao` + `FirebaseSyncClient.syncTombstones` | Hoàn thiện |
| 10 | OCR đọc ảnh voucher | `OcrService` (Tesseract `vie + eng`) | `OcrHelper.kt` (Google ML Kit) | Hoàn thiện |
| 11 | Cơ sở dữ liệu cục bộ & Migration an toàn | SQLite v7 (`pre_migration_*` online backup) | Room v2 (`MIGRATION_1_2` + `backupPreMigrationIfNeeded`) | Hoàn thiện |
| 12 | Chống trùng lặp thông báo & voucher | `NotificationRepository` + `content_hash` | `NotificationDao` + `VoucherDao.findByHash` | Hoàn thiện |
| 13 | Voucher Manager & Favorites | `VoucherRepository` + `main_window.py` | `VoucherEntity` + `PrimaryScreens.kt` / `SecondaryScreens.kt` | Hoàn thiện |
| 14 | Setup Wizard 6 bước & 4 Operating Modes | `ui/setup_wizard.py` | `SetupWizardAndStatusScreens.kt` | Hoàn thiện |
| 15 | System Status & Diagnostic Report sạch bí mật | `EnvironmentService.build_diagnostic_report` | `MainViewModel.buildDiagnosticReportJson` | Hoàn thiện |
| 16 | Lưu trữ bí mật cấp hệ điều hành | `SecurityService` (Credential Manager + DPAPI) | `SecureStorage` (Android Keystore `EncryptedSharedPreferences`) | Hoàn thiện |
| 17 | Script môi trường & đóng gói EXE/MSIX/APK | `install.bat`, `build.bat`, `msix/build_msix.ps1` | `setup_android.bat`, `build_apk.bat`, `install_apk.bat` | Hoàn thiện |
| 18 | GitHub Actions CI/CD V7.0 | `.github/workflows/windows-build.yml`, `release.yml` | `.github/workflows/android-build.yml`, `release.yml` | Hoàn thiện |
| 19 | **Price Tracker (Lịch sử giá & So sánh sàn)** | `PriceTrackerService` + `v7_pages.py` | `V7Engines.summarizePriceGroups` + `PriceTrackerScreen` | Mới V7.0 |
| 20 | **Wishlist & Cảnh báo giá mục tiêu/kỷ lục** | `WishlistRepository` + `PriceTrackerService` | `WishlistDao` + `V7Engines.matchWishlistItem` | Mới V7.0 |
| 21 | **Quản lý ngân sách mua sắm theo tháng** | `BudgetRepository` + tự cộng khi `PURCHASED` | `BudgetDao` + `WishlistAndBudgetScreen` | Mới V7.0 |
| 22 | **Reminder Scheduler (Lịch nhắc săn sale)** | `ReminderService` + khôi phục lúc mở app | `ReminderWorker` + `BootCompletedReceiver` + `RemindersScreen` | Mới V7.0 |
| 23 | **AI Learning & Đề xuất giải thích lý do** | `AILearningService` + 4 trọng số tùy chỉnh | `V7Engines.recommendVouchers` + `RecommendationsAndAiLearningScreen` | Mới V7.0 |
| 24 | **AI Shopping Assistant (Offline + Gemini)** | `ShoppingAssistantService` (grounded SQLite) | `GeminiClient.askGroundedAssistant` + `V7Engines.answerShoppingAssistantOffline` | Mới V7.0 |
| 25 | **Security Scanner & Safe Link Warning Gate** | `SecurityScannerService` + chặn auto-open | `V7Engines.scanUrl` + `SafeLinkWarningDialog` + `ZaloNotificationListener` | Mới V7.0 |
| 26 | **Backup/Restore nhất quán, CSV/JSON & Update SHA-256** | `DatabaseManager` + `VoucherRepository` + `UpdateManagerService` | `VoucherRepository` JSON/CSV + `V7Engines.parseGitHubRelease` / `verifySha256` | Mới V7.0 |
