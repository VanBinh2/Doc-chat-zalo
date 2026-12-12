# RC6 Release Edition (7.0.1)
Nguồn RC5 Clean; không thay đổi cơ chế Notification Listener. Nhóm phải phát thông báo hệ thống. Không có Playwright/Accessibility. Không xóa bảng dữ liệu nhắc lịch để tránh lỗi migration.

## Phát hành GitHub
1. Sao lưu AppData và mã nguồn. Chép nội dung dự án vào repo VanBinh2/Doc-chat-zalo, không chép .venv, config cá nhân, vault hoặc khóa ký. Commit và push main.
2. Tạo khóa Android bằng JDK: `keytool -genkeypair -v -keystore smartvoucher.jks -alias smartvoucher -keyalg RSA -keysize 2048 -validity 10000`. Nếu đã có khóa ký APK cũ, dùng đúng khóa đó để giữ dữ liệu. Không commit khóa. Trong PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path 'smartvoucher.jks').Path)) | Set-Clipboard`.
3. GitHub Settings > Secrets and variables > Actions: tạo ANDROID_KEYSTORE_BASE64, ANDROID_STORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD. Lưu khóa an toàn ngoài repo.
4. PowerShell trên Windows: `$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=SmartVoucherAI' -CertStoreLocation Cert:\CurrentUser\My`; `$pw = Read-Host 'PFX password' -AsSecureString`; `Export-PfxCertificate -Cert $cert -FilePath smartvoucher.pfx -Password $pw`; `Export-Certificate -Cert $cert -FilePath smartvoucher.cer`. Dùng cùng chứng chỉ cho các bản sau. Base64 PFX tương tự bước 2. Tạo WINDOWS_PFX_BASE64 và WINDOWS_PFX_PASSWORD trong GitHub Secrets. Chỉ chia sẻ CER công khai, không chia sẻ PFX.
5. Actions > RC6 Release Build > Run workflow. Khi cả hai job thành công, workflow tạo draft release v7.0.1 với APK, Setup EXE, MSIX và SHA256SUMS.txt. Kiểm tra artifact thực tế trước khi Publish release. Nếu chạy lại sau khi draft đã tạo, xử lý draft cũ trước.
6. MSIX tự ký: trên máy cá nhân, xác minh chứng chỉ CER do chính bạn tạo, nhập vào Trusted People của Local Computer (quyền quản trị), rồi mở MSIX. EXE Setup chưa ký Authenticode, không có package identity nên quyền đọc thông báo có thể không hoạt động; ưu tiên MSIX. Không cài đồng thời hai bản để tránh trùng listener. OCR Windows vẫn cần Tesseract và gói vie/eng riêng nếu sử dụng.
7. Android: APK ký bằng khóa cố định; bật quyền cài ứng dụng từ nguồn này và quyền truy cập thông báo. APK cũ khác chữ ký không thể cập nhật tại chỗ; sao lưu trước, không tự gỡ.

## Kiểm thử trước công bố
- Windows: cài MSIX, cấp quyền đọc thông báo, bật nhóm Zalo thử nghiệm, kiểm tra từ khóa khớp/không khớp, chạy nền, cập nhật, mở lại dữ liệu.
- Android: cài APK, cấp quyền listener, thử khóa màn hình, nhóm bật thông báo, lọc và chống trùng, Firebase/Gemini nếu cấu hình.
- 38 unit tests Python chạy thành công trên Linux; compileall thành công. Chưa chạy GUI, Gradle, PyInstaller, Inno Setup, MSIX hoặc GitHub Actions thực tế. Không có bộ cài nhị phân trong ZIP. Không tích hợp Tesseract vào bộ cài; chưa hoàn thiện toàn bộ UI/UX, chỉ bổ sung tìm menu, ẩn/hiện menu và bo góc Material 3.
