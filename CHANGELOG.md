# CHANGELOG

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
