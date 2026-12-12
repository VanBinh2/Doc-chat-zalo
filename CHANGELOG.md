# CHANGELOG

## [7.0.1] – Smart Voucher AI V7.0 RC6 – CI & Release Packaging Fix

### Sửa lỗi Android
- **Chuẩn hóa tên sản phẩm (`V7Engines.kt`)**: Sửa regex trong `canonicalizeProductName()` dùng biên Unicode `(?<![\p{L}\p{N}])` / `(?![\p{L}\p{N}])` và bổ sung loại bỏ các từ khuyến mãi tiếng Việt (`giảm`, `giam`, `còn`, `con`, `giá`, `gia`, `ưu đãi`, `mã ...`) cùng hậu tố tiền tệ `đ`/`vnđ`, khắc phục lỗi không khớp khóa chuẩn hóa trong `V7FullEditionTest.testCanonicalizationVariantAndPriceSummary`.
- **FileProvider cho APK cập nhật (`file_paths.xml`)**: Bổ sung `<cache-path name="apk_updates_cache" path="updates/" />` để `UpdateManagerScreen` mở trình cài đặt cho tệp APK đã xác minh SHA-256 trong `cacheDir/updates/`.
- **Kiểm tra cập nhật (`VoucherRepository.kt`)**: Bổ sung fallback đọc asset `SHA256SUMS.txt` từ GitHub Release nếu `assets[].digest` không có sẵn, vẫn giữ nguyên cơ chế từ chối cài đặt nếu thiếu SHA-256.
- **Unit Test (`V7FullEditionTest.kt`)**: Bổ sung kiểm thử chuẩn hóa cụm từ khuyến mãi và giá `119.000đ` (tổng số assertion tăng, không xóa test cũ).

### Sửa lỗi Windows, MSIX & PyInstaller
- **MSIX Manifest (`windows/msix/AppxManifest.xml`)**: Sắp xếp lại thứ tự phần tử trong `<Capabilities>` đúng chuẩn XSD `AppxManifestTypes.xsd` (`<Capability>` -> `<uap3:Capability Name="userNotificationListener" />` -> `<rescap:Capability Name="runFullTrust" />`).
- **MSIX Build Script (`windows/msix/build_msix.ps1`)**: Dọn dẹp thư mục tạm `dist\msix_stage` trong khối `finally` và xác minh tệp `.msix` đầu ra có dung lượng > 0 byte.
- **Vòng đời Logger & AppContext (`app_context.py`, `main_window.py`, test suite)**: Bổ sung `AppContext.close()` để dừng `WindowsNotificationListenerService` và đóng sạch `RotatingFileHandler` trên `data/logs/app.log`; gọi `close()` trong `MainWindow.closeEvent()` và tất cả các bộ test (`test_smart_voucher_v6.py`, `test_v6_1_setup_and_resilience.py`, `test_v7_full_edition.py`) tránh lỗi khóa file `WinError 32`.
- **PyInstaller & Đường dẫn đóng gói (`settings.py`, `build.bat`, `requirements-lock.txt`)**: Hỗ trợ `sys._MEIPASS` trong `get_base_dir()`, bổ sung `--collect-submodules winrt` và `--hidden-import keyring.backends.Windows`, đồng thời khóa rõ `winrt-Windows.Storage.Streams==4!10.0.28000.2957` trong `requirements-lock.txt`.
- **Dọn dẹp thư mục trùng lặp**: Xóa 4 tệp trùng lặp bị commit nhầm dưới `windows/windows/` từ commit `5706cb2`.

### Sửa lỗi GitHub Actions (`.github/workflows/`)
- **`windows-build.yml` & `release.yml`**: Tạo môi trường ảo `.venv` riêng biệt cho Python 3.12 trên runner Windows để tránh xung đột với các công cụ cài sẵn (`pipx`/global site-packages), kiểm tra `$LASTEXITCODE` sau từng lệnh, bổ sung đầy đủ cờ PyInstaller và kiểm tra chữ ký MSIX.
- **`android-build.yml` & `release.yml`**: Bổ sung `yes | "$SDKMANAGER" --licenses >/dev/null || true` khi cần cài đặt gói Android SDK 35, xác minh đủ 4 Android signing secrets và `apksigner verify --verbose`.
- **`release.yml` (`publish`)**: Kiểm tra đầy đủ 3 file (`SmartVoucherAI.apk`, `SmartVoucherAI_Setup.exe`, `SmartVoucherAI_V7_Windows.msix`) trước khi tạo `SHA256SUMS.txt` và xử lý an toàn trường hợp tag hoặc Draft Release `v7.0.1` đã tồn tại (không tự động publish khi chưa được xác nhận).

---

## [7.0.0] – Smart Voucher AI V7.0 – Full Edition

### Nâng cấp tích lũy & Bảo toàn dữ liệu
- Giữ nguyên 100% tính năng V5, V6, V6.1, V6.2 (Setup Wizard 6 bước, Bộ lọc Offline/Gemini/Firebase/Full, OCR Tesseract/ML Kit, System Status, Credential Manager/DPAPI & Android Keystore).
- **Di trú không mất dữ liệu**:
  - Windows SQLite nâng cấp lên `SCHEMA_VERSION = 7`, tự động sao lưu `pre_migration_v{ver}_to_v7_*.db` trước khi nâng cấp.
  - Android Room nâng cấp lên `version = 2` kèm `MIGRATION_1_2` và `backupPreMigrationIfNeeded()`, loại bỏ hoàn toàn `.fallbackToDestructiveMigration()` (giữ nguyên `applicationId = "com.smartvoucherai.v5"`).

### Tính năng mới triển khai đầy đủ trên cả Windows & Android
1. **Price Tracker**: Chuẩn hóa tên sản phẩm, tách thương hiệu/biến thể (`630g`, `900ml`, `size 42`), thống kê min/max/avg, biểu đồ xu hướng giá, so sánh sàn và cảnh báo giảm sâu/kỷ lục.
2. **Wishlist & Quản lý ngân sách tháng**: Thêm danh sách mong muốn có `target_price` / `max_budget`, tự động khớp khi có voucher mới và tự động cộng chi tiêu ngân sách khi người dùng chọn **Đã mua**.
3. **Reminder Scheduler**: Lập lịch nhắc hết hạn / bắt đầu sale / tùy chỉnh `(5p, 15p, 30p, 1h, 1 ngày)`, chống trùng `notification_key`, khôi phục sau khởi động lại (Android `BootCompletedReceiver` + `WorkManager`).
4. **AI Learning cục bộ**: Lưu sự kiện phản hồi (`FAVORITE`, `PURCHASED`, `NOT_INTERESTED`, `SKIPPED`), xếp hạng đề xuất có giải thích lý do, tùy chỉnh 4 trọng số, bật/tắt cá nhân hóa và xóa lịch sử học.
5. **AI Shopping Assistant**: Hỏi đáp deal dựa trên dữ liệu cục bộ SQLite/Room (Offline miễn phí hoặc Gemini Free Tier chia sẻ quota ngày, khóa đồng bộ và prompt chống bịa thông tin).
6. **Security Scanner & Safe Link Gate**: Quét heuristic URL nghi ngờ (`http`, `hxxp`, shortener, IP trực tiếp, Punycode/homograph, typosquatting, TLD rủi ro cao, OTP/phishing), chặn tự động mở link mức `MEDIUM`/`HIGH` ở thông báo và chi tiết voucher.
7. **Backup / Restore & Import / Export**: Sao lưu SQLite online backup API, sao lưu/nhập JSON đã lọc bỏ bí mật (`FORBIDDEN_BACKUP_SETTINGS`), kiểm tra schema và xuất/nhập CSV/JSON voucher.
8. **GitHub Releases Update Manager**: Kiểm tra bản mới theo SemVer, tải và đối chiếu SHA-256 bắt buộc (xóa ngay nếu sai hash).
9. **Two-Way Tombstone Sync & Firestore Rules V7**: Đồng bộ bảng `tombstones` hai chiều chống hồi sinh bản ghi đã xóa; giới hạn retry hàng đợi (`MAX_QUEUE_RETRIES = 5`); mở rộng `firestore.rules` và `firestore.indexes.json` cho các collection V7.

---

## [6.1.0] – Smart Voucher AI V6.1 – Automatic Setup & Configuration
- Tự động cô lập Python 3.12 `.venv`, `requirements-lock.txt`, Setup Wizard 6 bước, Gemini Free Tier có khóa quota & test mẫu, Firebase Spark không lưu mật khẩu thuần, ConfigManager và 9 tài liệu tiếng Việt.

## [6.0.0] – Smart Voucher AI V6 – Free Edition
- Kiến trúc mô-đun hóa Windows Desktop (PySide6 + SQLite) & Android Native (Kotlin + Jetpack Compose + Room + ML Kit).
