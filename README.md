# Smart Voucher AI V7.0 – Full Edition (Free Edition)

Ứng dụng săn deal, lọc thông báo voucher từ nhóm Zalo trên **Windows 10/11 (Python 3.12 + PySide6)** và **Android Native (Kotlin + Jetpack Compose)** với chi phí vận hành **0 đồng/tháng**. V7.0 Full Edition nâng cấp tích lũy toàn bộ nền tảng V5, V6, V6.1, V6.2 đồng thời triển khai đầy đủ hệ thống theo dõi giá, wishlist & ngân sách, nhắc lịch săn sale, AI học sở thích cục bộ, trợ lý mua sắm, kiểm tra bảo mật liên kết, sao lưu/khôi phục nhất quán, cập nhật có xác minh SHA-256 và đồng bộ xóa Tombstone hai chiều.

- **Hoạt động độc lập trên từng thiết bị**: Android xử lý thông báo nền 24/24 ngay cả khi PC tắt; Windows dùng `WinRT UserNotificationListener` + MSIX Package Identity.
- **Cô lập Python 3.12**: Các script `.bat` trên Windows gọi đích danh `py -3.12` và môi trường ảo `windows\.venv\`, không ảnh hưởng tới Python mặc định khác trên máy.
- **Không cần hạ tầng trả phí**: Không Ollama, không Docker, không VPS, không Root Android.
- **4 Chế độ vận hành linh hoạt**: `Offline Mode` -> `Gemini Mode` -> `Firebase Mode` -> `Full Mode`.

---

## 1. Tính năng nổi bật ở V7.0 Full Edition

1. **Kế thừa trọn vẹn V5 / V6 / V6.1 / V6.2**: Setup Wizard 6 bước, System Status + Diagnostic Report sạch bí mật, lọc tiếng Việt không dấu/từ đồng nghĩa/Regex/Fuzzy, chống trùng lặp, OCR Tesseract (`vie + eng`) & Google ML Kit, Gemini Free Tier có khóa quota luồng + `Retry-After` + cache, Firebase Spark Auth/Firestore không lưu mật khẩu thuần.
2. **Price Tracker (Lịch sử giá thực tế)**: Tự động chuẩn hóa tên sản phẩm, tách thương hiệu và dung tích/kích thước biến thể (`630g`, `900ml`, `size 42`), thống kê min / max / trung bình, vẽ biểu đồ xu hướng giá, so sánh ưu đãi giữa các sàn TMĐT và cảnh báo giá thấp kỷ lục / % giảm sâu.
3. **Wishlist & Ngân sách tháng**: Theo dõi sản phẩm mục tiêu (`targetPrice`, `maxBudget`), tự động đối chiếu khi có voucher mới và cập nhật ngân sách chi tiêu theo từng danh mục/tháng khi người dùng đánh dấu **Đã mua**.
4. **Reminder Scheduler (Lịch nhắc Flash Sale / Hết hạn)**: Hỗ trợ các mốc báo trước `(5p, 15p, 30p, 1h, 1 ngày)` hoặc hẹn giờ tùy chỉnh, chống lặp theo `notification_key`, khôi phục tự động sau khởi động lại (Windows `AppContext` & Android `BootCompletedReceiver` + `WorkManager`).
5. **AI Learning & Đề xuất cá nhân hóa**: Ghi nhận phản hồi (`FAVORITE`, `PURCHASED`, `NOT_INTERESTED`, `SKIPPED`), điều chỉnh trọng số ngay trên thiết bị, giải thích lý do đề xuất rõ ràng và cho phép bật/tắt hoặc xóa lịch sử học bất kỳ lúc nào.
6. **AI Shopping Assistant**: Trả lời câu hỏi săn deal dựa **chỉ trên dữ liệu thật trong SQLite/Room** (Offline miễn phí hoặc Gemini Free Tier dùng chung hạn mức ngày + prompt chống bịa thông tin).
7. **Security Scanner & Safe Link Gate**: Phát hiện heuristic URL nghi ngờ (`http://`, `hxxp://`, rút gọn link, IP trực tiếp, Punycode `xn--`/homograph, typosquatting giả mạo sàn, TLD rủi ro cao, cụm từ dụ nhập OTP/mật khẩu), chặn mở nhanh một chạm với mức `MEDIUM`/`HIGH` và hiển thị hộp thoại xác nhận an toàn.
8. **Sao lưu / Khôi phục nhất quán & CSV/JSON**: Sao lưu SQLite online backup API (`pre_migration_*` tự động khi nâng cấp schema V6 -> V7; Room `MIGRATION_1_2` không dùng `fallbackToDestructiveMigration`), xuất/nhập JSON sao lưu không chứa API Key/Token/Mật khẩu và xuất/nhập voucher CSV/JSON.
9. **Update Manager (GitHub Releases + SHA-256)**: Kiểm tra bản mới từ GitHub Releases theo SemVer, đối chiếu SHA-256 bắt buộc (tự xóa tệp nếu sai checksum và không tự chạy nhị phân chưa xác minh).
10. **Đồng bộ Tombstone hai chiều & Retry giới hạn**: Ngăn bản ghi đã xóa trên một thiết bị hồi sinh khi đồng bộ lại từ thiết bị khác; giới hạn tối đa 5 lần thử lại trong `sync_queue`.

---

## 2. Cấu trúc dự án

- `windows/` — Ứng dụng Windows Desktop (Python 3.12, PySide6 Fluent Design, SQLite schema v7, MSIX manifest & build scripts, 3 bộ test `unittest`).
- `android/` — Ứng dụng Android Native (Kotlin, Jetpack Compose M3, Room v2, DataStore, Keystore, WorkManager, NotificationListenerService, ML Kit, unit tests).
- `firebase/` — `firestore.rules`, `firestore.indexes.json`, `firebase.json` và hướng dẫn Spark miễn phí.
- `docs/` — Bộ tài liệu hướng dẫn cài đặt & xử lý sự cố tiếng Việt.
- `.github/workflows/` — `windows-build.yml`, `android-build.yml`, `release.yml`.

---

## 3. Hướng dẫn nhanh

### Windows 10/11
```cmd
check_environment.bat
install.bat
run.bat
```
Đóng gói EXE & MSIX trên Windows:
```cmd
build.bat
powershell -ExecutionPolicy Bypass -File windows\msix\build_msix.ps1
```

### Android Native
```cmd
android\setup_android.bat
android\build_apk.bat
android\install_apk.bat
```

Xem thêm: [`FEATURE_MATRIX.md`](FEATURE_MATRIX.md), [`MIGRATION_GUIDE.md`](MIGRATION_GUIDE.md), [`TEST_REPORT.md`](TEST_REPORT.md), [`CHANGELOG.md`](CHANGELOG.md), [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md).

## RC6
Xem [RC6_RELEASE_GUIDE.md](RC6_RELEASE_GUIDE.md) để tạo bộ cài và phát hành.
