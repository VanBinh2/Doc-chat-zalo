# BÁO CÁO PHÂN TÍCH, SỬA LỖI VÀ KIỂM TRA BUILD – SMART VOUCHER AI V7.0 RC6 (v7.0.1)

- **Repository**: `https://github.com/VanBinh2/Doc-chat-zalo`
- **Commit gốc phân tích**: `b9e394f8df24bd0b09da8b3d4356c5dbf11b8706` (nhánh `main`)
- **Nhánh sửa lỗi**: `fix/rc6-ci-release`

---

## 1. Phân tích lượt GitHub Actions thất bại trước đó

| Workflow | Run ID | Commit | Bước lỗi ghi nhận từ GitHub API | Ghi chú |
| --- | --- | --- | --- | --- |
| `Android Build & Test` | `48989603654` | `b9e394f` | Step 7: `Run Android Unit Tests` (`./gradlew testDebugUnitTest --no-daemon`) | API trả HTTP 403 khi tải raw log (không có token), đã phân tích trực tiếp mã nguồn commit `b9e394f`. |
| `Windows Build & Test` | `48989603612` | `b9e394f` | Step 4: `Install Windows dependencies (Python 3.12)` | Cài trực tiếp global site-packages không qua `.venv`, dùng `pip` thay vì `python -m pip` trong `.venv` và chạy `python -m pip check`. |
| `RC6 Release Build` | `48988068650` | `5706cb2` | Android Step 6 & Windows Step 4 | Chạy trên commit cũ `5706cb2` (trước khi `b9e394f` sửa constructor test Android và namespace MSIX). |

---

## 2. Danh sách lỗi tìm thấy và nguyên nhân gốc

1. **`V7Engines.canonicalizeProductName` sai kết quả chuẩn hóa tiếng Việt (Android Unit Test FAIL)**:
   - *Nguyên nhân gốc*: Regex loại bỏ từ khuyến mãi trong `android/app/src/main/java/com/smartvoucher/ai/domain/V7Engines.kt` thiếu các từ độc lập `giảm`, `giam`, `còn`, `con`, `giá`, `gia` và dùng ranh giới từ ASCII `\b` (không nhận diện ranh giới sau ký tự có dấu như `á`, `ã`, `đ`). Do đó `"Dầu gội Clear Men 630g giảm 40% còn 125k"` tạo key `"dau-goi-clear-men-630g-giam"` khác với `"dau-goi-clear-men-630g"` trong `V7FullEditionTest.testCanonicalizationVariantAndPriceSummary`.
   - *Cách sửa*: Dùng biên Unicode `(?<![\p{L}\p{N}])` / `(?![\p{L}\p{N}])`, tách regex mã khuyến mãi giữ phân biệt chữ hoa cho mã, và bổ sung `giảm|giam|còn|con|giá|gia`.

2. **Thiếu root `updates/` trong `file_paths.xml` (Android Runtime Bug)**:
   - *Nguyên nhân gốc*: `VoucherRepository.downloadAndVerifyApk()` lưu tệp vào `context.cacheDir/updates/`, nhưng `android/app/src/main/res/xml/file_paths.xml` chỉ khai báo `ocr/`. Khi người dùng bấm cài APK từ `UpdateManagerScreen`, `FileProvider.getUriForFile()` sẽ ném `IllegalArgumentException`.
   - *Cách sửa*: Thêm `<cache-path name="apk_updates_cache" path="updates/" />`.

3. **Thiếu fallback đọc `SHA256SUMS.txt` khi kiểm tra cập nhật Android (`VoucherRepository.kt`)**:
   - *Nguyên nhân gốc*: `release.yml` phát hành `SHA256SUMS.txt`, nhưng `checkGitHubUpdate` chỉ đọc `asset.digest` và `release.body`.
   - *Cách sửa*: Bổ sung đọc `SHA256SUMS.txt` từ release assets nếu `asset.digest` trống; vẫn chặn tuyệt đối nếu không có SHA-256.

4. **Thứ tự `<Capabilities>` trong `windows/msix/AppxManifest.xml` chưa chuẩn XSD**:
   - *Nguyên nhân gốc*: Commit `b9e394f` đã sửa đúng namespace `uap` (`.../uap/windows10`) và `uap3` (`.../uap/windows10/3`), nhưng `<rescap:Capability Name="runFullTrust" />` vẫn đứng trước `<uap3:Capability Name="userNotificationListener" />`, sai thứ tự `CT_Capabilities` (`CapabilityChoice` trước `RestrictedCapabilityChoice`) trong `AppxManifestTypes.xsd`.
   - *Cách sửa*: Đưa `<uap3:Capability Name="userNotificationListener" />` lên trước `<rescap:Capability Name="runFullTrust" />`.

5. **Script `windows/msix/build_msix.ps1` chưa dọn thư mục staging & kiểm tra kích thước gói**:
   - *Cách sửa*: Dọn `dist\msix_stage` trong khối `finally` khi đóng gói thành công và kiểm tra `(Get-Item $OutMsix).Length -gt 0`.

6. **Cài đặt Python không cô lập trong CI (`windows-build.yml`, `release.yml`)**:
   - *Nguyên nhân gốc*: Cài vào Python toàn cục trên `windows-latest` dễ xung đột dependency với `pipx`/gói cài sẵn khi chạy `pip check`, thiếu kiểm tra `$LASTEXITCODE` sau mỗi lệnh PowerShell, và thiếu cờ `--add-data "config.example.json;."`, `--collect-submodules winrt`, `--hidden-import keyring.backends.Windows` cho PyInstaller.
   - *Cách sửa*: Tạo `.venv` riêng biệt, dùng `.\.venv\Scripts\python.exe -m pip`, kiểm tra `$LASTEXITCODE` từng bước, đồng bộ cờ PyInstaller ở cả `windows-build.yml`, `release.yml` và `windows/build.bat`. Bổ sung xử lý `sys._MEIPASS` trong `get_base_dir()`.

7. **Vòng đời `AppContext` & `FileHandler` trên Windows + tệp trùng lặp `windows/windows/`**:
   - *Nguyên nhân gốc*: `AppContext` chưa có hàm `close()` tường minh để dừng thread listener và đóng `RotatingFileHandler`; ngoài ra commit `5706cb2` tạo nhầm 4 tệp trùng dưới `windows/windows/`.
   - *Cách sửa*: Thêm `AppContext.close()`, gọi từ `MainWindow.closeEvent()` và các bộ test; xóa thư mục trùng `windows/windows/`.

8. **Xử lý Draft Release & tag `v7.0.1` trong `release.yml`**:
   - *Nguyên nhân gốc*: `gh release create v7.0.1` sẽ thất bại nếu Draft Release `v7.0.1` đã tồn tại từ lượt chạy trước.
   - *Cách sửa*: Kiểm tra sự tồn tại và trạng thái `isDraft`; cập nhật/ghi đè asset (`--clobber`) nếu đang là Draft, từ chối ghi đè nếu đã là bản phát hành chính thức.

---

## 3. Bảng trạng thái kiểm thử & xác minh (Trung thực)

| Hạng mục | Trạng thái | Ghi chú thực tế |
| --- | --- | --- |
| Windows Python syntax (`compileall`) | **PASS** | `python3 -m compileall -q app main.py tests` thoát mã 0. |
| Windows Unit & Integration Tests (38 tests) | **PASS** | Chạy đủ 38/38 test (`Ran 38 tests in 1.930s OK`), 0 `ResourceWarning`. Lưu ý: trên Linux không có `keyring` nên `test_15_16_17` mô phỏng `sys.modules["keyring"]` khi `find_spec("keyring")` là `None`; trên Windows `.venv` sẽ dùng `keyring` thật. |
| Kiểm tra metadata PyPI cho `requirements-lock.txt` | **PASS** | Xác minh đầy đủ package, wheel Python 3.12 `win_amd64` và phụ thuộc bắc cầu qua PyPI JSON API. |
| Kiểm tra checksum `gradle-wrapper.jar` & PNG MSIX assets | **PASS** | `gradle-wrapper.jar` khớp SHA-256 `49849512...`; 3 ảnh MSIX đúng định dạng PNG (150x150, 44x44, 50x50). |
| Android Kotlin / Gradle / Manifest / `V7Engines` / `V7FullEditionTest` | **STATIC VERIFIED** | Đã kiểm tra tĩnh toàn bộ mã nguồn; chưa biên dịch được trong container vì không có JDK 17 / Android SDK. |
| Android Unit Test / Lint / APK Release / `apksigner` | **NOT TESTED** | Môi trường Linux container không cài Android SDK 35 & JDK 17; cần chạy trên GitHub Actions (`Android Build & Test` / `RC6 Release Build`). |
| Windows PyInstaller EXE / Inno Setup / MakeAppx / SignTool | **NOT TESTED** | Môi trường Linux container không có Windows OS, Windows SDK (`makeappx.exe`, `signtool.exe`) và Inno Setup; cần chạy trên `windows-latest` runner. |
| GitHub Actions (`Android Build & Test`, `Windows Build & Test`, `RC6 Release Build`) | **NOT TESTED** | Chưa push lên GitHub vì không có quyền ghi trực tiếp và cần xác nhận của bạn trước khi push. |
