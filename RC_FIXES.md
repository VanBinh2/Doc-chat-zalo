# V7.0 Release Candidate – bản sửa

Giữ mã nguồn V7 gốc, không thay thế các module. Sửa gitignore, fingerprint thông báo Windows, bỏ mở URL trực tiếp từ toast (mở trong ứng dụng), icon MSIX và kiểm tra lỗi đóng gói, versionCode 9, cấu hình xuất schema Room, đóng connection trong fixture test. Workflow release chỉ build artifact kiểm thử thủ công, không tự phát hành APK debug/MSIX chưa ký. Windows CI kiểm tra pip và bắt buộc MSIX.

Kiểm thử Linux: compileall và 33/33 unittest đạt; không có ResourceWarning trong lần chạy. Kiểm tra git add dry-run thấy AppDatabase.kt; YAML và XML parse được.

Chưa build Windows/Android; chưa xác minh namespace MSIX bằng Windows SDK; chưa ký APK/MSIX, chưa kiểm tra dependencies trên Windows, chưa xác minh Gradle distribution checksum, chưa chạy Room migration test trên Android, chưa xác minh Firebase rules/tombstone trên dịch vụ thật. Chưa bổ sung tray, autostart, quiet hours hoặc NotificationChanged. Không phải bản Stable. APK debug chỉ để thử nghiệm; không gỡ bản cũ nếu chưa sao lưu dữ liệu.
