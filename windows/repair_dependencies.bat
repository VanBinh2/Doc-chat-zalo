@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "LOG_DIR=%LOCALAPPDATA%\SmartVoucherAI\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%" >nul 2>&1
set "REPAIR_LOG=%LOG_DIR%\repair_dependencies.log"
echo [%DATE% %TIME%] Bat dau sua chua dependencies > "%REPAIR_LOG%"

echo ============================================================
echo   SUA CHUA VA KHOI PHUC DEPENDENCIES - V7.0
echo ============================================================
echo.

py -3.12 --version >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python 3.12 ^(py -3.12^). Hay cai Python 3.12 64-bit truoc.
    pause
    exit /b 11
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)" >nul 2>&1
    if errorlevel 1 (
        echo [THONG TIN] .venv hien tai khong phai Python 3.12. Dang xoa de tao lai...
        rmdir /s /q ".venv"
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Dang tao lai .venv bang Python 3.12...
    py -3.12 -m venv .venv >> "%REPAIR_LOG%" 2>&1
    if errorlevel 1 (
        echo [LOI] Khong tao duoc .venv. Xem log: %REPAIR_LOG%
        pause
        exit /b 12
    )
)

echo [2/4] Don dep cache pip va cap nhat pip/setuptools/wheel...
".venv\Scripts\python.exe" -m pip cache purge >> "%REPAIR_LOG%" 2>&1
".venv\Scripts\python.exe" -m pip install --upgrade pip setuptools wheel >> "%REPAIR_LOG%" 2>&1
if errorlevel 1 (
    echo [LOI] Khong nang cap duoc pip. Kiem tra Internet va thu lai.
    pause
    exit /b 13
)

echo [3/4] Cai dat lai dependencies theo requirements.txt ^(--upgrade --force-reinstall^)...
".venv\Scripts\python.exe" -m pip install --upgrade --force-reinstall -r requirements.txt >> "%REPAIR_LOG%" 2>&1
if errorlevel 1 (
    echo [LOI] Cai dat lai dependencies that bai. Xem log: %REPAIR_LOG%
    pause
    exit /b 14
)

echo [4/4] Kiem tra pip check va import thu vien...
".venv\Scripts\python.exe" -m pip check >> "%REPAIR_LOG%" 2>&1
".venv\Scripts\python.exe" -c "import PySide6, keyring, PIL, pytesseract, winrt.windows.ui.notifications.management, winrt.windows.ui.notifications, winotify, PyInstaller; print('REPAIR_OK')" >> "%REPAIR_LOG%" 2>&1
if errorlevel 1 (
    echo [LOI] Van con loi import sau khi sua chua. Hay xem log: %REPAIR_LOG%
    pause
    exit /b 15
)

echo.
echo [HOAN TAT] Da sua chua va xac minh toan bo dependencies trong .venv Python 3.12!
echo            Log: %REPAIR_LOG%
pause
exit /b 0
