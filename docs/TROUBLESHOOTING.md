# Xử lý sự cố thường gặp – Smart Voucher AI V6.1

Trước khi tự sửa tay, hãy mở mục **14. Trạng thái hệ thống** (Windows) hoặc **Cài đặt > Trạng thái hệ thống** (Android) và bấm **Kiểm tra tất cả** để xem chẩn đoán tự động. Bạn cũng có thể sao chép **Báo cáo chẩn đoán JSON** (đã tự ẩn toàn bộ API key, token, mật khẩu và email đầy đủ).

---

## 1. Windows báo nhầm sang Python 3.15 hoặc thiếu PySide6 / winrt
- **Nguyên nhân**: Máy cài Python 3.15 làm mặc định nên chạy `python` sẽ gọi 3.15 thay vì 3.12.
- **Khắc phục**:
  1. Kiểm tra `py -3.12 --version`.
  2. Chạy `windows\repair_dependencies.bat` để xóa `.venv` cũ và tạo lại bằng `py -3.12 -m venv .venv` rồi cài theo `requirements-lock.txt`.
  3. Luôn mở ứng dụng qua `run.bat` hoặc `windows\.venv\Scripts\python.exe main.py`.

## 2. Windows không nhận thông báo Zalo (`UserNotificationListener`)
- **Nguyên nhân**: Windows 10/11 yêu cầu **MSIX Package Identity** cho WinRT `UserNotificationListener`, hoặc thông báo Zalo Desktop đang tắt.
- **Khắc phục**:
  1. Đóng gói bản MSIX qua `windows\msix\build_msix.ps1` (cần Windows SDK) và bật quyền trong **Settings > Privacy & security > Notifications**.
  2. Kiểm tra Zalo Desktop (`Zalo.exe`) đang bật thông báo popup.
  3. Nếu chưa đóng gói MSIX, mọi tính năng khác (Bộ lọc Offline, Gemini AI, OCR Tesseract, Kiểm thử mẫu, Đồng bộ Firebase) vẫn chạy bình thường.

## 3. Lỗi Gemini (`NO_KEY`, `INVALID_KEY`, `MODEL_NOT_FOUND`, `RATE_LIMIT`, `LIMIT_REACHED`)
- **NO_KEY / INVALID_KEY (HTTP 400/401/403)**: Kiểm tra Key lấy từ **Google AI Studio** (không nhầm với Firebase Web API Key), không chứa khoảng trắng dư.
- **MODEL_NOT_FOUND (HTTP 404)**: Bấm **Tải danh sách mô hình** để chọn model đang còn hỗ trợ (khuyến nghị `gemini-2.5-flash-lite`).
- **RATE_LIMIT (HTTP 429)**: Vượt hạn mức Free Tier của Google; ứng dụng tự nghỉ theo `Retry-After` (60s–900s) và tự chuyển sang Bộ lọc Offline.
- **LIMIT_REACHED**: Đã dùng hết giới hạn nội bộ ứng dụng trong ngày (0–100). Có thể tăng trong Cài đặt hoặc chờ ngày hôm sau.

## 4. Lỗi Firebase (`CONFIG_ERROR`, `AUTH_ERROR`, `RULES_ERROR`, `NETWORK_ERROR`)
- **CONFIG_ERROR**: Dùng nút **Dán firebaseConfig** để nhập chính xác `projectId`, `apiKey`, `appId`, `authDomain`.
- **AUTH_ERROR (`OPERATION_NOT_ALLOWED`, `INVALID_LOGIN_CREDENTIALS`)**: Vào Firebase Console > Authentication > Sign-in method bật **Email/Password**; nếu phiên hết hạn hãy đăng nhập lại.
- **RULES_ERROR (`PERMISSION_DENIED`)**: Chưa publish tệp `firebase/firestore.rules` lên Firestore Database -> Rules.

## 5. Lỗi OCR Tesseract trên Windows
- Kiểm tra trong **Cài đặt > OCR** hoặc **Trạng thái hệ thống**. Nếu thiếu, chọn file `tesseract.exe` thủ công hoặc bấm nút **Cài Tesseract qua Winget** (cần bạn xác nhận). Nếu thiếu `vie`, bổ sung `vie.traineddata` vào thư mục `tessdata\`.

## 6. Android không nhận thông báo khi tắt màn hình
- Vào **Cài đặt > Quyền**: kiểm tra đã bật **Notification Listener**, cấp **POST_NOTIFICATIONS** (Android 13+) và **Tắt tối ưu pin**. Khóa app trong màn hình Đa nhiệm nếu dùng Xiaomi/OPPO/Samsung/Vivo.

## 7. Cấu hình lỗi hoặc muốn đưa cài đặt về mặc định
- Nếu `config.json` trên Windows bị sửa sai cú pháp JSON, ứng dụng tự sao lưu vào `backups\corrupt_config_*.json` và tái tạo cấu hình hợp lệ.
- Để đặt lại cài đặt nhanh mà **vẫn giữ nguyên nhóm Zalo, nhu cầu và voucher đã lưu**, chọn **Khôi phục cấu hình mặc định** trong **Trạng thái hệ thống**.
