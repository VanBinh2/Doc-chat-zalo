@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

set "LOG_DIR=%LOCALAPPDATA%\SmartVoucherAI\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%" >nul 2>&1
set "INSTALL_LOG=%LOG_DIR%\install.log"
echo [%DATE% %TIME%] Bat dau cai dat Smart Voucher AI V7.0 > "%INSTALL_LOG%"

echo ============================================================
echo   CAI DAT TU DONG SMART VOUCHER AI V7.0 - FULL EDITION
echo ============================================================
echo.

echo [1/6] Kiem tra Python Launcher va Python 3.12 (64-bit)...
where py >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python Launcher ^(py^).
    echo       Hay cai Python 3.12 ^(64-bit^): winget install --id Python.Python.3.12 -e
    echo [LOI] Missing py launcher >> "%INSTALL_LOG%"
    pause
    exit /b 10
)

py -3.12 --version >> "%INSTALL_LOG%" 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python 3.12 ^(py -3.12^).
    echo       Luu y: He thong co the dang mac dinh Python 3.15, nhung du an chi dung Python 3.12.
    echo       Hay cai Python 3.12 ^(64-bit^) ma khong can go Python 3.15.
    echo [LOI] Missing Python 3.12 >> "%INSTALL_LOG%"
    pause
    exit /b 11
)

for /f "delims=" %%V in ('py -3.12 -c "import sys, struct; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}-{struct.calcsize(\"P\")*8}bit')"') do set "PY312_INFO=%%V"
echo [OK] Su dung Python: %PY312_INFO%
echo [OK] Python: %PY312_INFO% >> "%INSTALL_LOG%"

echo.
echo [2/6] Tao moi truong ao rieng .venv bang Python 3.12...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)" >nul 2>&1
    if errorlevel 1 (
        echo [CANH BAO] .venv cu khong dung Python 3.12. Dang tao lai .venv sach...
        rmdir /s /q ".venv"
    )
)

if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv >> "%INSTALL_LOG%" 2>&1
    if errorlevel 1 (
        echo [LOI] Khong the tao moi truong ao .venv. Xem log: %INSTALL_LOG%
        pause
        exit /b 12
    )
)
echo [OK] Moi truong ao .venv da san sang.

echo.
echo [3/6] Cap nhat pip, setuptools, wheel trong .venv...
".venv\Scripts\python.exe" -m pip install --upgrade pip setuptools wheel >> "%INSTALL_LOG%" 2>&1
if errorlevel 1 (
    echo [LOI] Khong the nang cap pip/setuptools/wheel. Kiem tra Internet va thu lai.
    echo       Log chi tiet: %INSTALL_LOG%
    pause
    exit /b 13
)

echo.
echo [4/6] Cai dat thu vien Python cho V7.0 (khong cai toan cuc)...
if exist "requirements-lock.txt" (
    echo      Dang thu cai dat theo requirements-lock.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt >> "%INSTALL_LOG%" 2>&1
    if errorlevel 1 (
        echo [CANH BAO] Cai theo lock file gap loi, chuyen sang requirements.txt...
        ".venv\Scripts\python.exe" -m pip install -r requirements.txt >> "%INSTALL_LOG%" 2>&1
        if errorlevel 1 (
            echo [LOI] Cai dat dependencies that bai! Xem log: %INSTALL_LOG%
            pause
            exit /b 14
        )
    )
) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt >> "%INSTALL_LOG%" 2>&1
    if errorlevel 1 (
        echo [LOI] Cai dat dependencies that bai! Xem log: %INSTALL_LOG%
        pause
        exit /b 14
    )
)

echo      Kiem tra import cac thu vien bat buoc...
".venv\Scripts\python.exe" -c "import PySide6, keyring, PIL, pytesseract, winrt.windows.ui.notifications.management, winrt.windows.ui.notifications, winotify, PyInstaller; print('IMPORTS_OK')" >> "%INSTALL_LOG%" 2>&1
if errorlevel 1 (
    echo [LOI] Mot hoac nhieu thu vien khong the import sau khi cai dat.
    echo       Hay chay windows\repair_dependencies.bat hoac xem log: %INSTALL_LOG%
    pause
    exit /b 15
)

".venv\Scripts\python.exe" -m pip check >> "%INSTALL_LOG%" 2>&1
if errorlevel 1 (
    echo [CANH BAO] pip check co canh bao xung dot nho; xem log: %INSTALL_LOG%
) else (
    echo [OK] Tat ca thu vien da cai dat va kiem tra thanh cong.
)

echo.
echo [5/6] Kiem tra Tesseract OCR (tuy chon, khong chan app)...
set "TESS_FOUND="
for /f "delims=" %%T in ('where tesseract 2^>nul') do (
    if not defined TESS_FOUND set "TESS_FOUND=%%T"
)
if not defined TESS_FOUND if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set "TESS_FOUND=C:\Program Files\Tesseract-OCR\tesseract.exe"
if not defined TESS_FOUND if exist "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe" set "TESS_FOUND=C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"

if defined TESS_FOUND (
    echo [OK] Tim thay Tesseract OCR tai: "%TESS_FOUND%"
    "%TESS_FOUND%" --list-langs 2>nul | findstr /i "^vie$" >nul
    if errorlevel 1 (
        echo [CANH BAO] Chua thay goi ngon ngu Tieng Viet ^(vie^). Xem docs\TESSERACT_SETUP.md de bo sung.
    ) else (
        echo [OK] Da co goi ngon ngu Tieng Viet ^(vie^).
    )
) else (
    echo [CANH BAO] Chua tim thay Tesseract OCR.
    echo            - App van chay day du tinh nang doc thong bao va loc voucher bang van ban/Gemini.
    echo            - De quet anh chup man hinh, hay xem docs\TESSERACT_SETUP.md hoac cau hinh trong app.
)

echo.
echo [6/6] Chay bo kiem thu don vi ^(Unit Test^)...
".venv\Scripts\python.exe" -m unittest discover -s tests -p "test_*.py" -v >> "%INSTALL_LOG%" 2>&1
if errorlevel 1 (
    echo [CANH BAO] Co unit test chua dat. Hay mo %INSTALL_LOG% de xem chi tiet.
) else (
    echo [OK] Unit tests da vuot qua thanh cong.
)

echo.
echo ============================================================
echo [HOAN TAT] Cai dat Smart Voucher AI V7.0 thanh cong!
echo            - Log cai dat: %INSTALL_LOG%
echo            - Chay ung dung: run.bat ^(hoac windows\run.bat^)
echo ============================================================
pause
exit /b 0
