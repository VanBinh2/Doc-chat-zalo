# Kiểm tra và dọn dẹp RC5

Nguồn: SmartVoucherAI_V7.0.rar. 130 tệp được giữ lại, nội dung trùng SHA-256 với bản RC5 trước khi bổ sung báo cáo này. Loại bỏ .venv và __pycache__/pyc khỏi bản phân phối; không xóa dữ liệu trên máy người dùng.

Kiểm thử Python: 38/38 thành công (2,153 giây, môi trường Linux Python 3.13). Chưa build Windows/Android, chưa kiểm thử Zalo/Gemini/Firebase thực tế. Gradle wrapper JAR khớp checksum trong CI, chưa đối chiếu nguồn chính thức. Chưa có checksum distribution, release signing, schema migration test trên thiết bị. ReminderWorker không phát thông báo nhưng vẫn còn mã tương thích và lịch cũ; giữ lại để tránh phá migration và đồng bộ. Không thể đọc nhóm Zalo không phát thông báo bằng Notification Listener.

Cài mới: chạy install.bat rồi run.bat trên Windows có Python 3.12. Nếu cập nhật tại thư mục cũ, giữ .venv và dữ liệu cá nhân. Không đưa .venv lên GitHub.
