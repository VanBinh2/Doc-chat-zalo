# Cấu hình Firebase Spark (Miễn phí) cho Smart Voucher AI V6.1

Ứng dụng sử dụng hoàn toàn gói **Firebase Spark (No-cost)** thông qua REST API chính thức (Firebase Auth Email/Password + Cloud Firestore). Không sử dụng Cloud Functions, Cloud Storage hay Cloud Run nên **không yêu cầu bật thẻ thanh toán (Blaze)**.

## 1. Cấu trúc dữ liệu Firestore

```text
users/{uid}
users/{uid}/groups/{groupId}
users/{uid}/preferences/{preferenceId}
users/{uid}/vouchers/{voucherId}
users/{uid}/favorites/{voucherId}
users/{uid}/devices/{deviceId}
users/{uid}/settings/general
users/{uid}/usage/{date}
```

> Lưu ý bảo mật: `gemini_api_key`, mật khẩu Firebase (`firebase_password`), `refresh_token`, `id_token`, lịch sử tin nhắn thô của nhóm không được theo dõi và ảnh riêng tư tuyệt đối không bao giờ được lưu lên Firestore.

## 2. Triển khai Security Rules

### Cách 1: Trực tiếp trên Firebase Console (Khuyên dùng, không cần cài CLI)
1. Mở [Firebase Console](https://console.firebase.google.com/) -> chọn Project gói **Spark (Miễn phí)**.
2. Vào **Authentication** -> **Sign-in method** -> bật **Email/Password**.
3. Vào **Firestore Database** -> **Create database** -> chọn **Start in production mode** -> khu vực `asia-southeast1` (Singapore).
4. Mở tab **Rules**, xóa nội dung mặc định, dán toàn bộ nội dung tệp `firebase/firestore.rules` và bấm **Publish**.
5. Lấy thông tin cấu hình tại **Project Settings** -> **Your apps** (Web App `</>`), sao chép `firebaseConfig` và dán vào nút **"Nhập cấu hình Firebase JSON"** ngay trong app Windows hoặc Android.

### Cách 2: Qua Firebase CLI (tùy chọn)
1. Cài Firebase CLI và đăng nhập: `firebase login`.
2. Sao chép `.firebaserc.example` thành `.firebaserc` và điền Project ID của bạn (hoặc chạy `firebase\deploy_rules.bat`).
3. Chạy `firebase\deploy_rules.bat` để đẩy `firestore.rules` và `firestore.indexes.json`.
