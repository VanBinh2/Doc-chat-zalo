# HƯỚNG DẪN NÂNG CẤP & DI TRÚ DỮ LIỆU SANG V7.0 FULL EDITION

Tài liệu này hướng dẫn nâng cấp an toàn từ **V5**, **V6** hoặc **V6.1/V6.2** lên **V7.0 – Full Edition** mà **không làm mất dữ liệu cũ**.

---

## 1. Windows Desktop (V5 / V6 / V6.1 -> V7.0)

1. **Dữ liệu hiện có được giữ tại**: `%LOCALAPPDATA%\SmartVoucherAI\`
   - Cơ sở dữ liệu: `database\smart_voucher_v6.db` (nếu bản cũ nằm ở thư mục gốc, V7.0 vẫn tự động di chuyển vào `database\`).
   - Bí mật (`gemini_api_key`, `firebase_refresh_token`, `firebase_id_token`): giữ nguyên trong Windows Credential Manager / DPAPI.
2. **Backup tiền nâng cấp tự động**:
   - Khi V7.0 mở cơ sở dữ liệu cũ (`user_version < 7`), `DatabaseManager` tự động tạo bản sao lưu nhất quán qua SQLite Online Backup API tại `%LOCALAPPDATA%\SmartVoucherAI\backups\pre_migration_v{ver}_to_v7_{timestamp}.db` trước khi tạo 7 bảng mới V7.0.
3. **Di trú từ V5 (`config.json`, `history.db`, `quota.db`)**:
   - Nếu chạy ở cùng thư mục chứa dữ liệu V5, V7.0 tiếp tục gọi `migrate_from_v5()` tự động đưa nhóm, nhu cầu, từ khóa, lịch sử deal và API key vào kho bảo mật V7.0.
4. **Cập nhật môi trường Windows**:
   - Chạy `check_environment.bat` để xác nhận Python 3.12 (`py -3.12`).
   - Chạy `install.bat` để cập nhật `.venv` và chạy toàn bộ bộ kiểm thử.
   - Chạy `run.bat` để khởi động **Smart Voucher AI V7.0**.

---

## 2. Android Native (V5 / V6 / V6.1 -> V7.0)

1. **Giữ nguyên Application ID**:
   - Android V7.0 giữ nguyên `applicationId = "com.smartvoucherai.v5"` (`versionCode = 8`, `versionName = "7.0.0"`) để cài đè trực tiếp lên V5/V6/V6.1 mà giữ nguyên toàn bộ Room DB, DataStore và Keystore.
2. **Room Database `version = 1 -> 2` (`MIGRATION_1_2`)**:
   - V7.0 **loại bỏ hoàn toàn** `.fallbackToDestructiveMigration()`.
   - Trước khi mở Room `version = 2`, `AppDatabase.backupPreMigrationIfNeeded()` sao chép file DB cũ vào `filesDir/backups/pre_v7_migration_{timestamp}.db`.
   - Sau đó `MIGRATION_1_2` tạo thêm 7 bảng mới (`price_history`, `wishlist_items`, `reminders`, `ai_learning_events`, `budgets`, `tombstones`, `security_scans`) mà giữ nguyên dữ liệu cũ.
3. **Cài đặt đè APK mới**:
   - Chạy `android\build_apk.bat` -> `android\install_apk.bat` (sử dụng `adb install -r`).

---

## 3. Firebase Spark (Triển khai Rules & Indexes V7.0)

Nếu bạn sử dụng **Firebase Mode** hoặc **Full Mode**, cần cập nhật `firebase/firestore.rules` và `firebase/firestore.indexes.json` lên dự án Firebase để đồng bộ các collection mới (`wishlist`, `price_history`, `reminders`, `budgets`, `tombstones`, `shopping_preferences`) và kích hoạt cơ chế xóa hai chiều Tombstone:

```cmd
cd firebase
deploy_rules.bat
```
Hoặc sao chép nội dung `firebase/firestore.rules` dán trực tiếp vào **Firebase Console -> Firestore Database -> Rules -> Publish**.
