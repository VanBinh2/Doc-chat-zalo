@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "APK_PATH=app\build\outputs\apk\debug\app-debug.apk"
set "ADB_BIN=adb"
where adb >nul 2>&1
if errorlevel 1 (
    if exist "%ANDROID_HOME%\platform-tools\adb.exe" (
        set "ADB_BIN=%ANDROID_HOME%\platform-tools\adb.exe"
    ) else if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" (
        set "ADB_BIN=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
    ) else (
        echo [LOI] Khong tim thay adb.exe. Hay them platform-tools vao PATH hoac kiem tra ANDROID_HOME.
        pause
        exit /b 1
    )
)

if not exist "%APK_PATH%" (
    echo [THONG TIN] Chua co %APK_PATH%. Dang chay build_apk.bat truoc...
    call build_apk.bat
    if errorlevel 1 exit /b 2
)

echo [1/2] Kiem tra thiet bi Android ket noi qua ADB...
"%ADB_BIN%" devices
echo [2/2] Dang cai dat APK len thiet bi...
"%ADB_BIN%" install -r "%APK_PATH%"
if errorlevel 1 (
    echo [LOI] Cai dat APK that bai. Hay kiem tra USB Debugging tren dien thoai va thu lai.
    pause
    exit /b 3
)

echo.
echo [HOAN TAT] Da cai dat Smart Voucher AI V6.1 len thiet bi Android!
echo            Sau khi mo app, lam theo Setup Wizard 6 buoc de cap quyen Doc thong bao Zalo.
pause
exit /b 0
