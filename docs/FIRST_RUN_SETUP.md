# Hướng dẫn thiết lập lần đầu – Setup Wizard 6 bước (V6.1)

Ở lần khởi chạy đầu tiên (hoặc bất kỳ lúc nào bạn chọn **Chạy lại Setup Wizard** trong Cài đặt), Smart Voucher AI V6.1 tự động mở trình hướng dẫn 6 bước đồng bộ trên cả Windows và Android.

---

## 1. Tổng quan 6 bước

1. **Bước 1 – Chào mừng**: Giới thiệu chế độ 0 đồng/tháng, nguyên tắc không đăng nhập tài khoản Zalo và chạy độc lập.
2. **Bước 2 – Kiểm tra môi trường**:
   - **Windows**: Kiểm tra Python 3.12, `.venv`, thư viện PySide6/WinRT, SQLite, Tesseract OCR (`vie`/`eng`), kết nối Internet.
   - **Android**: Kiểm tra Room SQLite, Android Keystore, ML Kit OCR tích hợp sẵn, quyền đọc thông báo và tối ưu pin.
3. **Bước 3 – Gemini API (Tùy chọn)**:
   - Có nút mở nhanh **Google AI Studio** lấy Key Free Tier.
   - Có nút Hiện/Ẩn Key, Tải danh sách mô hình và **Kiểm tra & Phân tích mẫu** với câu test chuẩn kèm độ trễ (ms) và JSON trả về.
   - Nhấn **Bỏ qua (Dùng Offline)** nếu bạn không muốn dùng AI.
4. **Bước 4 – Firebase Spark (Tùy chọn)**:
   - Có nút **Dán firebaseConfig JS/JSON** để điền tự động Project ID, Web API Key, App ID và Auth Domain (không dùng `eval`).
   - Hỗ trợ Đăng nhập / Đăng ký Email-Password (không lưu mật khẩu sau khi lấy token) và **Kiểm tra Firestore** (ghi -> đọc -> xóa thử nghiệm).
   - Nhấn **Bỏ qua** nếu chỉ dùng trên 1 thiết bị.
5. **Bước 5 – Quyền thông báo Zalo**:
   - **Windows**: Hướng dẫn kiểm tra Zalo Desktop (`Zalo.exe`) và trạng thái WinRT `UserNotificationListener` / MSIX Package Identity.
   - **Android**: Nút mở thẳng **Notification Listener Settings** và **Bỏ qua tối ưu pin**.
6. **Bước 6 – Hoàn tất**: Hiển thị **Chế độ hoạt động hiện tại** (`Offline Mode`, `Gemini Mode`, `Firebase Mode` hoặc `Full Mode`) và lưu trạng thái `setupCompleted: true` vào `config.json` / DataStore.

---

## 2. Cấu trúc thư mục dữ liệu chuẩn trên Windows

Dữ liệu cục bộ được tạo tự động tại `%LOCALAPPDATA%\SmartVoucherAI\` (có thể ghi đè bằng `SMART_VOUCHER_DATA_DIR`):

```text
%LOCALAPPDATA%\SmartVoucherAI\
├── config.json          # Cấu hình không chứa bí mật
├── vault.dat            # Kho bí mật DPAPI (kết hợp Windows Credential Manager)
├── database\
│   └── smart_voucher_v6.db
├── logs\                # Nhật ký xoay vòng đã ẩn API key/token/email
├── cache\
└── backups\             # Bản sao lưu khi reset hoặc khôi phục config lỗi
```
