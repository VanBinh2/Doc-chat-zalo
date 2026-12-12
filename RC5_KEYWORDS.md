# RC5 – Theo dõi từ khóa
- Từ khóa phù hợp có thể kích hoạt thông báo ngay cả khi không có giá/mã giảm. Dùng nhu cầu chung hoặc riêng; nhu cầu riêng phân cách dấu phẩy. Bộ lọc offline ưu tiên, Gemini bổ sung tùy chọn trên Windows.
- Ẩn menu/nút nhắc lịch, dừng timer Windows và worker Android; giữ dữ liệu lịch cũ để không mất dữ liệu.
- Windows: tự theo dõi khi mở sau setup, tùy chọn khay hệ thống và khởi động cùng Windows (mặc định không đăng ký). Thoát hoàn toàn từ menu khay.
- Giữ thông báo Zalo bật, tắt banner và âm thanh trong Windows Settings > System > Notifications > Zalo, giữ Notification Center bật. Android: đặt kênh thông báo Zalo Silent. Không tắt hoàn toàn thông báo nhóm; listener không đọc được tin không phát ra thông báo.
- Cần bật thông báo Smart Voucher AI, cấp quyền listener, thêm các nhóm và từ khóa. Nếu DND bật thì có thể không nhận cảnh báo.
- Không đọc trực tiếp chat đã tắt thông báo, không dùng API Zalo không chính thức. Windows mở Zalo, không đảm bảo đúng tin nhắn; Android phụ thuộc PendingIntent.
- Chưa kiểm thử Windows/Android thật, chưa build APK, chưa xác minh tự khởi động hoặc tray. Chưa bổ sung tự phục hồi listener hay tự đổi model Gemini. Không bảo đảm cảnh báo tức thời khi hệ điều hành trì hoãn.
- Kiểm thử Gemini cũ bật tùy chọn enrich để tiếp tục kiểm tra fallback/cache/cooldown.
