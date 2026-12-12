# Hướng dẫn cấu hình Dependencies tự động – Smart Voucher AI V6.1

Tài liệu này mô tả cơ chế cài đặt môi trường ảo cô lập trên **Windows 10/11 (64-bit)** và **Android** để Smart Voucher AI V6.1 chạy ổn định, không xung đột với Python 3.15 mặc định trên máy.

---

## 1. Nguyên tắc Python 3.12 trên Windows

Khi máy tính cài đồng thời nhiều bản Python (ví dụ `Python 3.15` làm mặc định và `Python 3.12`), toàn bộ script `.bat` trong dự án bắt buộc gọi qua Python Launcher:

```cmd
py -3.12
```

- **Tuyệt đối không dùng Python 3.15** để cài đặt hay chạy Smart Voucher AI (vì nhiều wheel nhị phân như `PySide6` và `winrt-*` chỉ hỗ trợ ổn định đến Python 3.12/3.13).
- **Không gỡ Python 3.15**: Các công cụ khác trên máy vẫn giữ nguyên Python 3.15 mặc định.
- **Không cài thư viện toàn cục**: Toàn bộ gói chỉ nằm trong `windows\.venv\`.

---

## 2. Danh sách tệp cấu hình & Script tự động

| Tệp | Tác dụng |
| :--- | :--- |
| `check_environment.bat` | Kiểm tra nhanh cả Windows (`py -3.12`, Tesseract) lẫn Android (`JAVA_HOME`, `ANDROID_HOME`, `adb`). |
| `windows\requirements.txt` | Dải phiên bản tương thích Python 3.12 64-bit (đã loại bỏ gói thừa, bổ sung `winrt-runtime`). |
| `windows\requirements-lock.txt` | Phiên bản chính xác đã kiểm chứng trên PyPI JSON API cho Python 3.12 64-bit. |
| `windows\install.bat` | Tạo `windows\.venv` bằng `py -3.12`, nâng cấp `pip`, ưu tiên cài `requirements-lock.txt`, kiểm tra import `PySide6` & `winrt-*` và chạy unit test. |
| `windows\run.bat` | Chạy ứng dụng trực tiếp bằng `windows\.venv\Scripts\python.exe` (tuyệt đối không chạy Python hệ thống). |
| `windows\repair_dependencies.bat` | Xóa sạch `.venv` hỏng và tạo lại môi trường ảo mới chuẩn Python 3.12. |
| `windows\build.bat` | Biên dịch file thực thi độc lập `SmartVoucherAI-Windows.exe` qua PyInstaller trong `.venv`. |
| `android\setup_android.bat` | Kiểm tra JDK 17, Android SDK 35, Gradle Wrapper JAR SHA-256 và biên dịch kiểm thử Android. |

---

## 3. Các thư viện Windows cốt lõi (Python 3.12)

- **Giao diện**: `PySide6` (Fluent Design, Light/Dark/System)
- **Bảo mật**: `keyring` (Windows Credential Manager) + `ctypes` Win32 DPAPI tích hợp sẵn
- **OCR ảnh**: `Pillow` + `pytesseract` (tùy chọn, không chặn khởi động nếu thiếu Tesseract)
- **WinRT Notification Listener**: `winrt-runtime`, `winrt-Windows.UI.Notifications.Management`, `winrt-Windows.UI.Notifications`, `winrt-Windows.ApplicationModel`, `winrt-Windows.Foundation`, `winrt-Windows.Foundation.Collections`
- **Thông báo Windows**: `winotify`
- **Đóng gói EXE**: `pyinstaller`

> Mọi nhật ký cài đặt được lưu tại `%LOCALAPPDATA%\SmartVoucherAI\logs\`. Nếu có lỗi cài đặt, script sẽ dừng ngay với mã thoát khác `0` và không bao giờ báo thành công giả.
