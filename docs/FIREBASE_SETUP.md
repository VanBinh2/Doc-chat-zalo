# Hướng dẫn thiết lập Firebase Spark Miễn phí (V6.1)

> **Lưu ý quan trọng**: **Firebase Web API Key** lấy từ `Project Settings -> Web App` **hoàn toàn khác** với **Gemini API Key** (Google AI Studio). Nếu chỉ dùng trên một thiết bị, bạn có thể bỏ qua Firebase để chạy Offline Mode.

---

## 1. Tạo Project Spark (Không bật thanh toán)

1. Truy cập [Firebase Console](https://console.firebase.google.com/) và tạo Project mới trên gói **Spark (No-cost)**.
2. Mở **Authentication > Sign-in method**, bật nhà cung cấp **Email/Password**.
3. Mở **Firestore Database > Create database**, chọn **Production mode**.
4. Mở tab **Rules**, dán toàn bộ nội dung tệp `firebase/firestore.rules` và nhấn **Publish** (hoặc chạy `firebase\deploy_rules.bat` nếu đã cài Firebase CLI).

---

## 2. Nhập cấu hình nhanh bằng `Dán firebaseConfig`

1. Vào **Project Settings** (biểu tượng bánh răng) -> **Your apps** -> thêm một Web App nhỏ nếu chưa có.
2. Sao chép đoạn `const firebaseConfig = { ... };` hoặc JSON.
3. Trong Smart Voucher AI (Windows hoặc Android), vào **Setup Wizard Bước 4** hoặc **Đồng bộ Firebase**, bấm **Dán firebaseConfig JS/JSON**.
4. Ứng dụng tự động tách an toàn `projectId`, `apiKey`, `appId`, `authDomain` (không dùng `eval`).

---

## 3. Đăng nhập, Token & Kiểm tra Firestore

- **Không lưu mật khẩu**: Từ V6.1, sau khi đăng nhập hoặc đăng ký thành công, ứng dụng chỉ lưu `refresh_token` và `id_token` trong DPAPI/Credential Manager (Windows) hoặc Android Keystore (Android), **tuyệt đối xóa và không lưu `firebase_password`**.
- **Kiểm tra Firestore thực tế**: Nút **Kiểm tra Firestore** thực hiện chuỗi ghi -> đọc -> xóa tài liệu thử `users/{uid}/devices/_conn_test` và phân biệt rõ 4 nhóm lỗi:
  1. `CONFIG_ERROR`: Thiếu hoặc sai định dạng Project ID / Web API Key.
  2. `AUTH_ERROR`: Chưa bật Email/Password, sai tài khoản, tài khoản bị khóa (`USER_DISABLED`) hoặc hết hạn token.
  3. `RULES_ERROR`: `PERMISSION_DENIED` do chưa Publish `firebase/firestore.rules`.
  4. `NETWORK_ERROR`: Mất kết nối mạng hoặc tường lửa chặn Google APIs.
