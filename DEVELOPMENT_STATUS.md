# TRẠNG THÁI PHÁT TRIỂN & KIỂM THỬ – SMART VOUCHER AI V7.0 FULL EDITION

- **Phiên bản**: `V7.0 – Full Edition` (`7.0.0`)
- **Kho mã nguồn**: `https://github.com/VanBinh2/Doc-chat-zalo`
- **Cập nhật lần cuối**: 2026-12-12

## 1. Bảng phân loại trạng thái kiểm thử (Trung thực theo môi trường thực thi)

| Hạng mục | Trạng thái | Kết quả quan sát thực tế |
| :--- | :--- | :--- |
| Biên dịch cú pháp Python (`python3 -m compileall -q`) | **Kiểm thử thực tế** | Đạt — Toàn bộ `windows/app`, `windows/main.py` và `windows/tests` biên dịch thành công trên Python 3.11 (Linux sandbox). |
| Bộ Unit & Integration Test Python V6 + V6.1 + V7.0 | **Kiểm thử thực tế** | Đạt **31 / 31** test (`11` V6 + `10` V6.1 + `10` V7.0) trong `2.244s`. Không có test bị skip hoặc mock che giấu lỗi logic lõi. |
| Kiểm tra cấu trúc JSON, XML Manifest, Gradle Wrapper SHA-256 & Kotlin tokenization | **Kiểm thử tĩnh** | Đạt — `3` file JSON, `7` file XML hợp lệ; `gradle-wrapper.jar` khớp SHA-256 `498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17`; `24` file `.kt` cân bằng dấu ngoặc, 0 `fallbackToDestructiveMigration()`, 0 `eval()`, 0 bí mật lộ trong `config.example.json`. |
| Giao diện PySide6, `.venv` Python 3.12, WinRT `UserNotificationListener`, MSIX, PyInstaller EXE | **Chưa thể chạy trực tiếp trong sandbox** | Sandbox là Linux headless (không có Windows 11 Desktop, `py -3.12`, PySide6 GUI, `Zalo.exe` hay Windows SDK). Cần chạy trên máy Windows 11 hoặc GitHub Actions (`windows-build.yml`). |
| Biên dịch Android Gradle (`testDebugUnitTest`, `lintDebug`, `assembleDebug`) | **Chưa thể chạy trực tiếp trong sandbox** | Sandbox không cài JDK 17 / Android SDK 35. Cần chạy `android\build_apk.bat` trên Windows hoặc GitHub Actions (`android-build.yml`). |
| Kết nối mạng thực tế Gemini AI & Firebase Auth/Firestore | **Kiểm thử bằng Mock HTTP** | Đã kiểm thử HTTP error matrix, khóa quota và đồng bộ Tombstone hai chiều bằng mock HTTP; kết nối live thực tế cần API Key & Project của người dùng. |

## 2. Hạng mục hoàn thành V7.0 Full Edition
- [x] Bảo toàn toàn bộ chức năng V5/V6/V6.1/V6.2 và bổ sung 26 nhóm chức năng V7.0 (xem `FEATURE_MATRIX.md`).
- [x] SQLite V7 (`db_manager.py`) + Room V2 (`AppDatabase.kt`) có backup tiền di trú và `MIGRATION_1_2` không phá hủy dữ liệu.
- [x] Đồng bộ Tombstone hai chiều + `firestore.rules` và `firestore.indexes.json` siết quyền `isOwner(uid)` & chặn trường bí mật.
- [x] Bộ test hồi quy & V7.0 mới (`test_v7_full_edition.py` + `V7FullEditionTest.kt`), cập nhật CI/CD `.github/workflows/*.yml` cho V7.0.0.
