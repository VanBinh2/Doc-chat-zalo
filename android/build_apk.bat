@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   BIEN DICH APK SMART VOUCHER AI V6.1
echo ============================================================
echo.

if not exist "local.properties" (
    call setup_android.bat
    if errorlevel 1 exit /b 1
)

echo [1/2] Chay Unit Test & Lint Debug...
call gradlew.bat testDebugUnitTest lintDebug
if errorlevel 1 (
    echo [LOI] Kiem tra test/lint that bai. Xem bao cao Gradle o tren.
    pause
    exit /b 2
)

echo [2/2] Dong goi Debug APK...
call gradlew.bat assembleDebug
if errorlevel 1 (
    echo [LOI] Bien dich APK that bai.
    pause
    exit /b 3
)

set "APK_OUT=app\build\outputs\apk\debug\app-debug.apk"
if exist "%APK_OUT%" (
    echo.
    echo [HOAN TAT] Da tao APK tai:
    echo            android\%APK_OUT%
    echo            Chay android\install_apk.bat de cai len dien thoai qua ADB.
) else (
    echo [CANH BAO] Khong tim thay file APK dau ra tai %APK_OUT%.
)
pause
exit /b 0
