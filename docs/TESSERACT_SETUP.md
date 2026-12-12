# Hướng dẫn cài đặt Tesseract OCR (Tùy chọn trên Windows)

Trên **Windows**, Smart Voucher AI V6.1 dùng **Tesseract OCR** (`vie + eng`) để đọc văn bản từ ảnh voucher kéo thả hoặc dán từ Clipboard. Trên **Android**, ứng dụng dùng **Google ML Kit** tích hợp sẵn nên không cần cài Tesseract.

> **Không chặn khởi động**: Nếu chưa cài Tesseract, Smart Voucher AI V6.1 vẫn mở bình thường và lọc thông báo Zalo bằng Bộ lọc Offline + Gemini AI.

---

## 1. Cách cài đặt nhanh từ giao diện V6.1 (Có hỏi xác nhận)

1. Mở **Setup Wizard (Bước 2)** hoặc vào **Cài đặt > OCR Tesseract**.
2. Nếu ứng dụng báo chưa tìm thấy `tesseract.exe`, nhấn nút **Cài Tesseract qua Winget**.
3. Hộp thoại xác nhận sẽ hiện ra trước khi thực thi lệnh:
   ```cmd
   winget install --id UB-Mannheim.TesseractOCR -e
   ```
4. Ứng dụng **không tự động sửa PATH hệ thống hay Windows Registry**. Khi cài xong, nhấn **Kiểm tra lại Tesseract** hoặc chọn trực tiếp tệp `tesseract.exe` bằng nút **Chọn file...**.

---

## 2. Đường dẫn kiểm tra mặc định & Tùy chỉnh

Smart Voucher AI tự động kiểm tra theo thứ tự:
1. Đường dẫn tùy chỉnh `ocr.tesseractPath` do bạn chọn (lưu trong `config.json`).
2. Biến môi trường `PATH` (`tesseract`).
3. `C:\Program Files\Tesseract-OCR\tesseract.exe`.
4. `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`.

---

## 3. Bổ sung gói ngôn ngữ tiếng Việt (`vie.traineddata`)

Nếu khi cài UB-Mannheim Tesseract bạn quên tích chọn **Additional language data -> Vietnamese (`vie`)**:
1. Tải tệp `vie.traineddata` chính thức từ kho `tesseract-ocr/tessdata_fast` trên GitHub.
2. Chép vào thư mục `C:\Program Files\Tesseract-OCR\tessdata\`.
3. Nhấn **Kiểm tra lại Tesseract** trong mục **Trạng thái hệ thống** hoặc **Cài đặt** để xác nhận hiển thị `đầy đủ vie + eng`.
4. Nếu chưa có `vie`, Smart Voucher AI tự lùi về `eng` để không làm treo chức năng OCR.
