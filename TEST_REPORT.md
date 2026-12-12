# BÁO CÁO KIỂM THỬ – SMART VOUCHER AI V7.0 FULL EDITION

- **Ngày thực hiện**: 2026-12-12
- **Môi trường kiểm thử tại chỗ**: Linux sandbox (Python 3.11) — chạy kiểm thử logic lõi Windows Python, biên dịch bytecode và kiểm tra tĩnh toàn bộ Android/Firebase/JSON/XML.

## 1. Kết quả chạy kiểm thử tự động thực tế

### 1.1 Biên dịch & Kiểm tra toàn bộ mã nguồn Python
- Lệnh: `python3 -m compileall -q SmartVoucherAI_V7/windows/app SmartVoucherAI_V7/windows/main.py SmartVoucherAI_V7/windows/tests`
- Kết quả: **PASS (Exit code 0)**

### 1.2 Bộ Unit & Integration Test Python (`unittest discover`)
- Lệnh: `python3 -m unittest discover -s SmartVoucherAI_V7/windows/tests -p "test_*.py" -v`
- Tổng số test thực thi: **31 tests** (`Ran 31 tests in 2.244s`) — **31 PASS, 0 FAIL, 0 SKIP**:
  - `test_smart_voucher_v6.py`: **11 / 11 PASS** (nhận diện nhóm, trích xuất giá/mã/%/URL, tiếng Việt không dấu, chống trùng lặp, từ khóa loại trừ, Gemini fallback, Firebase sync queue & retry, ẩn PII/bí mật, migration V5, OCR mock, mã kết thúc bằng K & cooldown).
  - `test_v6_1_setup_and_resilience.py`: **10 / 10 PASS** (kiểm tra Python 3.12 & thiếu thư viện, Tesseract ready/missing không chặn khởi động, Setup Wizard & `ConfigManager` lọc bí mật, Gemini test mẫu & HTTP error matrix, khóa quota đa luồng, `firebaseConfig` không `eval` + bỏ mật khẩu + Firestore probe, 4 chế độ & báo cáo chẩn đoán sạch, khôi phục config & di chuyển DB, `verify_api_key`).
  - `test_v7_full_edition.py`: **10 / 10 PASS**:
    1. Migration SQLite V6 -> V7 tạo backup `pre_migration_v6_to_v7_*.db` và bảo toàn 100% nhóm, voucher, yêu thích.
    2. Price Tracker chuẩn hóa sản phẩm, tách biến thể (`630g`, `900ml`, `size 42`), so sánh sàn, cảnh báo giá thấp kỷ lục & Wishlist.
    3. Wishlist & Ngân sách tháng tự động cộng chi tiêu khi phản hồi `PURCHASED` và phát hiện vượt ngân sách.
    4. Reminder Scheduler với đủ preset `(5, 15, 30, 60, 1440)`, chống trùng `notification_key`, sửa/hủy, khôi phục sau restart và chỉ kích hoạt 1 lần.
    5. AI Learning cục bộ (`PURCHASED` / `NOT_INTERESTED`), giải thích lý do, tắt cá nhân hóa và xóa lịch sử.
    6. AI Shopping Assistant Offline & Gemini mode dùng chung quota `daily_ai_limit=1`, tự fallback khi hết lượt, prompt cấm tự bịa.
    7. Security Scanner kiểm tra ma trận link an toàn, `http://`, `bit.ly`, `hxxp://`, IP trực tiếp, Punycode `xn--`, typosquatting, `.tk` + `otp` và lưu lịch sử quét trong pipeline.
    8. Update Manager so sánh SemVer, xác minh SHA-256 hợp lệ, tự xóa tệp và báo cảnh báo bảo mật khi sai SHA-256, từ chối chạy khi thiếu checksum.
    9. Backup SQLite nhất quán, Backup/Import JSON không chứa bí mật + kiểm tra schema lỗi, Export/Import CSV & JSON voucher.
    10. Đồng bộ Tombstone hai chiều ngăn voucher đã xóa trên Thiết bị A hồi sinh trên Thiết bị B + `sync_queue` dừng retry sau `max_attempts=5`.

### 1.3 Kiểm tra tĩnh (Static Validation)
- JSON hợp lệ: **3 / 3** file (`config.example.json`, `firebase.json`, `firestore.indexes.json`).
- XML hợp lệ: **7 / 7** file (`AndroidManifest.xml`, `AppxManifest.xml`, `strings.xml`, `backup_rules.xml`, `data_extraction_rules.xml`, v.v.).
- Gradle Wrapper JAR SHA-256: khớp **`498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17`**.
- Kotlin Tokenized Static Check (`SmartVoucherAI_V7/android/**/*.kt`): **24 / 24** file cân bằng `{}`, `()`, **0** `fallbackToDestructiveMigration` trong `src/main`, **0** lời gọi `eval()`.

## 2. Hạng mục cần chạy trên môi trường đích / GitHub Actions
Vì sandbox Linux không có Windows 11 Desktop, Python 3.12 + PySide6 GUI, JDK 17 hay Android SDK 35, các bước biên dịch/chạy thực tế sau được thực hiện trên máy người dùng hoặc GitHub Actions (`windows-build.yml`, `android-build.yml`):
- Windows: `check_environment.bat` -> `install.bat` -> `run.bat` -> `build.bat` -> `msix\build_msix.ps1`.
- Android: `cd android && gradlew testDebugUnitTest lintDebug assembleDebug` (bao gồm cả `OfflineAndPipelineTest.kt` và `V7FullEditionTest.kt`).
