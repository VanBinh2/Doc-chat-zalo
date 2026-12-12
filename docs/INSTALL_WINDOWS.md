# Hướng dẫn cài đặt và đóng gói trên Windows 10/11

## 1. Yêu cầu hệ thống
- Windows 10 hoặc Windows 11 (64-bit).
- Python **3.12** (nếu chưa có: `winget install --id Python.Python.3.12 -e`).
- *(Tùy chọn cho OCR)* Tesseract OCR (UB-Mannheim) kèm gói ngôn ngữ `vie` và `eng`.

## 2. Cài đặt và chạy bằng CMD
Mở Command Prompt tại thư mục giải nén `SmartVoucherAI_V6`:

```cmd
install.bat
```

Sau khi cài xong môi trường ảo `.venv` và chạy kiểm thử thành công, khởi động ứng dụng bằng:

```cmd
run.bat
```

## 3. Đóng gói file EXE và MSIX
Để tạo file thực thi độc lập `windows\dist\SmartVoucherAI-Windows.exe`:

```cmd
build.bat
```

### Lưu ý quan trọng về Windows Notification Listener
- Windows 10/11 thường yêu cầu **Package Identity** (đóng gói dạng MSIX có khai báo capability `userNotificationListener`) để `UserNotificationListener` nhận thông báo hệ thống ổn định.
- Trong thư mục `windows\msix\` đã có sẵn `AppxManifest.xml` và script `build_msix.ps1` (xuất `windows\dist\SmartVoucherAI_V6_Windows.msix` khi máy có Windows SDK `makeappx.exe`).
- Nếu bạn chạy trực tiếp từ Python (`.venv`) hoặc `.exe` đơn lẻ mà Windows trả về `AccessStatus.Denied` hoặc `Unspecified`, hãy đóng gói MSIX bằng Windows SDK (`makeappx.exe` + chứng chỉ tự ký cục bộ `New-SelfSignedCertificate` & `signtool.exe`), cài đặt gói MSIX và bật quyền đọc thông báo trong **Settings > Privacy & security > Notifications**.
- Nếu bật tùy chọn **Ẩn thông báo Zalo gốc trong Action Center sau khi đọc**, ứng dụng chỉ xóa thông báo khỏi Action Center *sau khi* đã đọc xong nội dung và chỉ với các nhóm đang theo dõi (tuy nhiên Windows chỉ kích hoạt listener khi toast được phát ban đầu nên âm thanh/popup ban đầu vẫn do thiết lập trong Zalo PC quyết định).
- Nếu không dùng được Notification Listener trên một máy cụ thể, bạn vẫn có thể sử dụng **OCR ảnh (kéo thả / dán Clipboard)** và **Kiểm thử mẫu** ngay trong giao diện.
