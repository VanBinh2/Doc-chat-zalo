# PHÂN TÍCH MÃ NGUỒN SMART VOUCHER AI V5 – FREE EDITION

> Tài liệu này ghi lại kết quả kiểm tra và phân tích toàn bộ mã nguồn từ nhánh `main` của repository `https://github.com/VanBinh2/Doc-chat-zalo` (commit `370a23dd4c0edc4978c601c48689aba83c9405d0`) trước khi tiến hành nâng cấp lên **V6 – Free Edition**.

---

## 1. Tổng quan kiến trúc V5 hiện tại

V5 sử dụng mô hình hai ứng dụng độc lập giao tiếp qua Firebase Spark (Authentication REST API + Firestore REST API) mà không cần máy chủ trung gian hay Ollama:

- **Windows Desktop**: Python + Tkinter (`gui.py`), WinRT `UserNotificationListener` (`windows.py`), bộ lọc từ khóa & Gemini REST (`engine.py`), quản lý nhóm (`groups.py`), đồng bộ Firebase REST (`firebase_sync.py`), SQLite đơn giản (`history.db` + `quota.db`).
- **Android Native**: Java thuần (`MainActivity.java`, `Reader.java`, `Ai.java`, `Sync.java`), AGP 8.7.3, Compile/Target SDK 35, Min SDK 26, Google ML Kit Text Recognition `16.0.1`, lưu trữ cấu hình và lịch sử bằng `SharedPreferences`.
- **Firebase**: `firebase/firestore.rules` bảo vệ đường dẫn `users/{uid}/{document=**}`.

---

## 2. Phân tích chi tiết từng tệp tin V5

### 2.1. Thành phần Windows & lõi Python

| Tệp | Chức năng hiện tại | Vấn đề / Lỗi phát hiện |
| :--- | :--- | :--- |
| `gui.py` | Giao diện Tkinter một cửa sổ chứa form nhập liệu cấu hình, Listbox nhóm, các nút đồng bộ/OCR/lịch sử/bắt đầu/dừng. | 1. **Lỗi khởi động (Crash)**: Đọc `config.json` ngay dòng 8 mà không tạo mặc định nếu thiếu (`config.json` nằm trong `.gitignore`).<br>2. **Lỗi kiểu dữ liệu**: `save()` lưu `daily_limit` dưới dạng `str`, không kiểm tra giá trị 0–100.<br>3. **Chặn UI Thread**: `ocr()` và `sync()` chạy đồng bộ trên luồng giao diện.<br>4. **Bảo mật**: Lưu `api_key` và `firebase_password` dạng văn bản thuần vào `config.json`.<br>5. **UX hạn chế**: Dùng `simpledialog`, thiếu Dashboard, quản lý voucher, tìm kiếm/lọc, xuất CSV/JSON, Dark/Light mode. |
| `windows.py` | Vòng lặp polling mỗi 2 giây qua `winrt` `UserNotificationListener` đọc thông báo `ToastGeneric` có chứa `"zalo"`, đối chiếu nhóm và gọi `classify()`. | 1. **Thiếu MSIX / Package Identity**: `UserNotificationListener` trên Windows 10/11 thường trả về `AccessStatus.Denied` hoặc `Unspecified` nếu ứng dụng Python chưa đóng gói MSIX có khai báo capability `userNotificationListener`.<br>2. **Nhận diện nhóm cứng nhắc**: Chỉ kiểm tra `parts[0]` khớp tuyệt đối tên nhóm, bỏ sót trường hợp Zalo Desktop hiển thị `Tên nhóm: Người gửi` hoặc tin gom nhóm.<br>3. **Ghi đè biến**: Dòng 24 gán lại biến `c = select_group(...)`.<br>4. **Thiếu quản lý nhật ký, kiểm thử mẫu, âm thanh/DND**. |
| `engine.py` | Chuẩn hóa Unicode (`norm`), lọc từ khóa regex `(?<!\w)kw(?!\w)`, đếm hạn mức `quota.db` và gọi Gemini REST `generateContent`. | 1. **Bỏ sót tin dùng từ đồng nghĩa**: `if not fallback['match']: return fallback` chặn mọi tin không khớp từ khóa cứng trước khi tới AI, làm mất giá trị ngữ nghĩa.<br>2. **Hạn mức không hoàn lại khi lỗi**: `reserve(c)` tăng bộ đếm TRƯỚC khi gọi API; nếu gặp HTTP 429/401/mất mạng vẫn bị tính mất lượt.<br>3. **Thiếu trích xuất Offline**: Không nhận diện giá tiền (`199k`, `1.200.000đ`), % giảm giá, mã voucher (`SHOE50`), từ khóa loại trừ, hay fuzzy matching.<br>4. **Schema AI sơ sài**: Chỉ lấy `match, product, voucher, price, url`, thiếu `category, brand, originalPrice, salePrice, discountPercent, expiryDate, priority, reason`.<br>5. **Không cache kết quả** và model mặc định hardcode `gemini-2.5-flash-lite`. |
| `groups.py` | Hàm `select_group(title, config)` đối chiếu tên nhóm sau `norm()`. | Chỉ hỗ trợ danh sách phẳng `{name, needs, enabled}`; thiếu ID nội bộ, từ khóa ưu tiên/loại trừ riêng, danh mục, khoảng giá, mức giảm giá tối thiểu, độ ưu tiên, nhập/xuất. |
| `firebase_sync.py` | Giao tiếp REST với Identity Toolkit và Firestore (`/settings/main`, `/deals/{sha256}`). | 1. **Đăng nhập lại mỗi request**: Gọi `signInWithPassword` liên tục thay vì lưu & làm mới `refreshToken`.<br>2. **Thiếu hàng đợi Offline**: Mất mạng là mất dữ liệu đồng bộ.<br>3. **Không phân trang & không tách collection**: Gói toàn bộ object vào field `payload` stringValue. |
| `history.py` | Script CLI in toàn bộ bảng `deals` trong `history.db`. | Không hỗ trợ tìm kiếm, xóa, xuất file hay di trú dữ liệu. |
| `install.bat` & `requirements.txt` | Tạo `.venv` Python 3.12, cài `winrt-*`, `winotify`, `Pillow`, `pytesseract`, mở `gui.py`. | Thiếu kiểm tra Tesseract OCR, thiếu `run.bat`, `build.bat`, `uninstall.bat`, thiếu dependency cho UI hiện đại & bảo mật DPAPI/Credential Manager. |

### 2.2. Thành phần Android Native

| Tệp | Chức năng hiện tại | Vấn đề / Lỗi phát hiện |
| :--- | :--- | :--- |
| `build.gradle` & `settings.gradle` & `prepare-gradle.bat` | Cấu hình AGP 8.7.3, SDK 35, Min SDK 26, ML Kit 16.0.1; script tải Gradle 8.9 tạo wrapper. | Thiếu `gradlew`, `gradlew.bat`, `gradle-wrapper.properties`, Kotlin, Jetpack Compose, Material 3, Room, DataStore, WorkManager, Android Keystore. |
| `AndroidManifest.xml` | Khai báo `INTERNET`, `POST_NOTIFICATIONS`, `MainActivity`, `Reader` (`BIND_NOTIFICATION_LISTENER_SERVICE`). | Thiếu khai báo `RECEIVE_BOOT_COMPLETED` / xử lý khởi động lại dịch vụ, thiếu `FileProvider`/camera/share intent cho OCR ảnh từ ứng dụng khác. |
| `MainActivity.java` | Giao diện Java `LinearLayout` trong `ScrollView`, nhập nhóm dạng văn bản `Tên | Nhu cầu`, chọn ảnh OCR, nút đồng bộ. | 1. Giao diện cũ, không có Bottom Navigation / Dashboard / danh sách voucher.<br>2. Lưu `api_key`, `firebase_password` dạng plaintext trong `SharedPreferences`.<br>3. Lưu lịch sử voucher vào 1 chuỗi `SharedPreferences` cắt ngắn ở 50.000 ký tự. |
| `Reader.java` | `NotificationListenerService` lọc `com.zing.zalo`, kiểm tra từ khóa, gọi `Ai.limited()`, lưu `SharedPreferences`, gửi thông báo và thử đồng bộ. | 1. Không đọc `EXTRA_MESSAGES` (MessagingStyle nhiều tin nhắn) và `EXTRA_TEXT_LINES` (InboxStyle thu gọn).<br>2. Tạo lại `NotificationChannel` mỗi lần có thông báo; không kiểm tra quyền `POST_NOTIFICATIONS` trước khi `notify()`.<br>3. Bộ nhớ `seen` mất khi tiến trình bị hệ điều hành thu hồi.<br>4. Thiếu nhận diện tên nhóm linh hoạt từ `EXTRA_CONVERSATION_TITLE` / `EXTRA_SUB_TEXT`. |
| `Ai.java` | Gọi Gemini REST bằng `HttpURLConnection`, giới hạn 30 lượt/ngày trong `SharedPreferences`. | 1. Trừ lượt trước khi gọi API thành công.<br>2. Chỉ trả `Boolean` (`true`/`false`/`null`), bỏ qua toàn bộ thông tin sản phẩm, giá, mã voucher, % giảm giá do AI trích xuất.<br>3. Không phân biệt HTTP 429, 401/403, timeout, JSON lỗi; không cache kết quả. |
| `Sync.java` | Đăng nhập email/mật khẩu mỗi lần gọi Firestore REST. | Không dùng `refreshToken`, không có hàng đợi retry `WorkManager`, không xử lý xung đột, ghi đè cấu hình khi tải về. |

### 2.3. Thành phần Firebase & Bảo mật

- **Kiểm tra lịch sử Git (`git log -p`)**: Đã kiểm tra toàn bộ 2 commit trên nhánh `main` (`c1df75f`, `370a23d`). **Không phát hiện API Key, mật khẩu hay thông tin bí mật nào bị commit.**
- **`firebase/firestore.rules`**: Đã có quy tắc cô lập theo `request.auth.uid == uid`, nhưng chưa tách quy tắc chi tiết cho từng subcollection (`groups`, `preferences`, `vouchers`, `favorites`, `devices`, `settings`, `usage`) và chưa kiểm tra kiểu/kích thước dữ liệu để chống ghi rác.

---

## 3. Đánh giá hiện trạng & Mục tiêu nâng cấp V6

### Chức năng giữ lại và bảo toàn
- Cơ chế hoạt động **0 đồng/tháng** (Gemini Free Tier + Firebase Spark + xử lý cục bộ trên Windows/Android, không VPS, không Docker, không Ollama).
- Tôn trọng quyền riêng tư: chỉ đọc thông báo hệ điều hành cung cấp cho ứng dụng Zalo, không Accessibility Service, không đăng nhập tài khoản Zalo.
- Tương thích ngược dữ liệu V5 (`config.json`, `history.db`, cấu trúc Firestore `/settings/main` & `/deals`).

### Các hạng mục trọng tâm của Smart Voucher AI V6
1. **Bảo mật**: Mã hóa khóa bí mật bằng Windows DPAPI / Credential Manager và Android Keystore (`EncryptedSharedPreferences` / AES-GCM); giữ `refreshToken`; ẩn/lọc thông tin cá nhân (SĐT, email) trước khi gửi Gemini.
2. **Cơ sở dữ liệu chuẩn hóa**: SQLite đa bảng trên Windows (`groups`, `preferences`, `keywords`, `notifications`, `vouchers`, `favorites`, `settings`, `ai_usage`, `sync_queue`, `devices`, `logs`) và Room Database trên Android, có Migration từ V5.
3. **Bộ lọc Offline thông minh**: Chuẩn hóa Unicode, tiếng Việt không dấu, từ đồng nghĩa, fuzzy matching, regex nhận diện giá/mã voucher/% giảm giá/URL, từ khóa loại trừ, chấm điểm mức độ phù hợp, nhập nhu cầu bằng ngôn ngữ tự nhiên.
4. **Gemini AI nâng cấp**: Kiểm tra kết nối, liệt kê mô hình khả dụng động, ưu tiên Flash-Lite, cache SHA-256 tránh gọi trùng, schema JSON 15 trường chuẩn, không trừ lượt khi lỗi mạng/401/429, fallback tự động sang Offline.
5. **Giao diện hiện đại**: PySide6 Fluent Design (15 màn hình, Light/Dark/System) trên Windows và Kotlin + Jetpack Compose Material Design 3 (Bottom Navigation + 16 màn hình) trên Android.
6. **OCR & Đồng bộ & Kiểm thử & CI/CD**: Tesseract OCR (kéo thả, clipboard) + ML Kit (thư viện, camera, share intent); hàng đợi đồng bộ Offline; bộ Unit/Integration Test; GitHub Actions và script đóng gói Windows + Gradle Wrapper Android.
