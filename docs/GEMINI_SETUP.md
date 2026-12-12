# Hướng dẫn tạo và kiểm tra Gemini API Free Tier (V6.1)

> **Tùy chọn**: Nếu bạn không nhập Gemini API Key, Smart Voucher AI V6.1 vẫn hoạt động đầy đủ ở **Offline Mode** với chi phí 0đ.

---

## 1. Tạo API Key miễn phí (Không gắn thẻ thanh toán)

1. Mở [Google AI Studio API Keys](https://aistudio.google.com/app/apikey) (hoặc bấm nút **Mở Google AI Studio** ngay trong Setup Wizard / Cài đặt Gemini).
2. Chọn **Create API Key** trên một Google Cloud Project ở trạng thái **Free Tier (không bật Billing)**.
3. Sao chép khóa (thường bắt đầu bằng `AIza...`) và dán vào ứng dụng:
   - **Windows**: Lưu trong **Windows Credential Manager + DPAPI** (báo lỗi rõ ràng nếu kho bảo mật hệ thống lỗi, tuyệt đối không lưu plain-text).
   - **Android**: Lưu trong **Android Keystore (`EncryptedSharedPreferences`)**.

---

## 2. Phân biệt hạn mức & Cơ chế kiểm soát V6.1

- **Hạn mức nội bộ ứng dụng** (0–100 lượt/ngày, mặc định 30):
  - Từ V6.1, bộ đếm sử dụng khóa luồng (`threading.Lock` trên Windows / `Mutex` trên Android) và **cộng lượt gọi ngay trước khi gửi HTTP `generateContent`** (bao gồm cả lệnh kiểm tra mẫu và các request lỗi mạng/429) để ngăn tuyệt đối tình trạng vượt giới hạn khi có nhiều thông báo cùng lúc.
  - Tin nhắn trùng đã lưu trong **AI Cache (SHA-256)** sẽ trả kết quả ngay lập tức và **không tiêu tốn lượt**.
- **Hạn mức dịch vụ Google AI Studio Free Tier**:
  - Do Google quy định theo phút/ngày. Nếu vượt quá, Google trả về HTTP `429` (kèm header `Retry-After` nếu có); ứng dụng tự kích hoạt thời gian nghỉ (60s–900s) và chuyển sang **Bộ lọc Offline** mà không làm mất thông báo.

---

## 3. Kiểm tra & Phân tích mẫu trực tiếp

Khi bấm **Kiểm tra & Phân tích mẫu** trong màn hình **Gemini AI** hoặc **Setup Wizard Bước 3**, ứng dụng thực hiện 3 bước:
1. Kiểm tra API Key không rỗng.
2. Gọi `/v1beta/models` để lấy danh sách mô hình hỗ trợ `generateContent` (ưu tiên `gemini-2.5-flash-lite`).
3. Gọi `generateContent` thực tế với câu mẫu:
   > *"Giày sneaker nam Adidas giảm 40%, giá 699.000 đồng, mã voucher SHOE40."*
4. Hiển thị độ trễ (`ms`), kết quả JSON trích xuất và ẩn hoàn toàn API Key khỏi thông báo lỗi/nhật ký.
