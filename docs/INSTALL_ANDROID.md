# Hướng dẫn biên dịch và cài đặt Android Native (APK)

## 1. Yêu cầu môi trường (khớp máy phát triển của bạn)
- JDK Eclipse Temurin **17** (`JAVA_HOME` đã cấu hình).
- Android SDK Platform **35**, Build Tools **35.0.0**, Platform Tools (ADB).
- Gradle **8.9** + Android Gradle Plugin **8.7.3**.
- Không cần Android Emulator — cài và kiểm thử trực tiếp trên điện thoại thật qua USB Debugging.

## 2. Biên dịch bằng CMD
Mở CMD tại thư mục `android`:

```cmd
cd android
gradlew.bat assembleDebug
```

> Lưu ý: Tệp nhị phân `gradle\wrapper\gradle-wrapper.jar` (Gradle 8.9 chính thức, SHA-256 `498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17`) đã được đóng gói sẵn. Nếu bị xóa hoặc thiếu, `gradlew.bat` sẽ tự động gọi `prepare-gradle.bat` để tải lại và xác minh SHA-256.

Đường dẫn APK đầu ra:
```text
android\app\build\outputs\apk\debug\app-debug.apk
```

## 3. Cài đặt lên điện thoại thật qua ADB
1. Bật **Nhà phát triển (Developer options)** và **Gỡ lỗi USB (USB Debugging)** trên điện thoại.
2. Kết nối cáp USB và chạy:

```cmd
"%ANDROID_HOME%\platform-tools\adb.exe" devices
"%ANDROID_HOME%\platform-tools\adb.exe" install -r app\build\outputs\apk\debug\app-debug.apk
```

## 4. Cấp quyền trên điện thoại
1. Mở **Smart Voucher AI** -> vào **Cài đặt > Quyền**:
   - Bật **Notification Listener** (Cho phép đọc thông báo).
   - Cho phép **POST_NOTIFICATIONS** (Android 13+).
   - Tắt tối ưu hóa pin (Battery Optimization) cho Smart Voucher AI để hoạt động ổn định khi tắt màn hình và khi máy tính tắt.
2. **Cách tránh làm phiền kép mà không mất dữ liệu**:
   - Không tắt hoàn toàn thông báo của Zalo trong Cài đặt hệ thống Android (vì sẽ khiến `NotificationListenerService` không nhận được sự kiện).
   - Thay vào đó, hãy vào từng nhóm săn sale ngay bên trong ứng dụng **Zalo > Tắt thông báo âm thanh** (giữ thông báo im lặng), hoặc bật tùy chọn **Ẩn thông báo Zalo gốc sau khi đọc (chỉ nhóm theo dõi)** trong **Cài đặt** của Smart Voucher AI (ứng dụng chỉ gọi `cancelNotification` *sau khi* đã đọc xong dữ liệu và không đụng tới các nhóm/chat cá nhân khác).

## 5. Ký bản phát hành (Release Signing)
Để cập nhật ứng dụng sau này không bị lỗi khác chữ ký, tạo keystore riêng tại máy cá nhân (không bao giờ commit lên Git):
```cmd
keytool -genkey -v -keystore release.jks -keyalg RSA -keysize 2048 -validity 10000 -alias smartvoucher
```
Cấu hình `signingConfigs` trong `android/app/build.gradle.kts` trỏ tới tệp cục bộ bên ngoài repo.
