@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

set "HAS_ERROR=0"
set "WARN_COUNT=0"

echo ============================================================
echo   KIEM TRA MOI TRUONG WINDOWS - SMART VOUCHER AI V7.0
echo ============================================================
echo.

echo [1/6] Kiem tra Python Launcher (py) va Python 3.12 64-bit...
where py >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python Launcher ^(py^).
    echo       Huong dan: Cai dat Python 3.12 ^(64-bit^) tu python.org hoac:
    echo       winget install --id Python.Python.3.12 -e
    set "HAS_ERROR=1"
    goto :check_venv
)

for /f "delims=" %%V in ('py -3.12 -c "import sys, struct; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} ({struct.calcsize(\"P\")*8}-bit)')" 2^>nul') do set "PY312_VER=%%V"
if not defined PY312_VER (
    echo [LOI] Khong tim thay Python 3.12 ^(py -3.12^). Khong dung Python 3.15 de chay app.
    echo       Huong dan: Cai Python 3.12 64-bit ^(khong can go Python 3.15^).
    set "HAS_ERROR=1"
) else (
    echo [OK] Python 3.12 san sang: %PY312_VER%
)

:check_venv
echo.
echo [2/6] Kiem tra moi truong ao .venv...
if not exist ".venv\Scripts\python.exe" (
    echo [CANH BAO] Chua co .venv\Scripts\python.exe. Hay chay windows\install.bat.
    set /a WARN_COUNT+=1
    goto :check_tesseract
)

for /f "delims=" %%V in ('".venv\Scripts\python.exe" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" 2^>nul') do set "VENV_VER=%%V"
echo [OK] .venv Python phien ban: %VENV_VER%
echo %VENV_VER% | findstr /b "3.12." >nul
if errorlevel 1 (
    echo [LOI] .venv khong dung Python 3.12 ^(%VENV_VER%^). Hay chay windows\repair_dependencies.bat.
    set "HAS_ERROR=1"
)

echo.
echo [3/6] Kiem tra cac thu vien bat buoc trong .venv...
".venv\Scripts\python.exe" -c "import sys; mods=['PySide6','keyring','PIL','pytesseract','winrt.windows.ui.notifications.management','winrt.windows.ui.notifications','winotify','PyInstaller','sqlite3']; missing=[]; [missing.append(m) for m in mods if __import__('importlib').util.find_spec(m) is None]; print('MISSING:' + ','.join(missing)) if missing else print('OK'); sys.exit(1 if missing else 0)"
if errorlevel 1 (
    echo [LOI] Thieu thu vien trong .venv. Chay windows\repair_dependencies.bat de sua.
    set "HAS_ERROR=1"
) else (
    echo [OK] Tat ca thu vien cot loi da duoc cai dat.
)

".venv\Scripts\python.exe" -m pip check >nul 2>&1
if errorlevel 1 (
    echo [CANH BAO] pip check phat hien xung dot thu vien. Chay windows\repair_dependencies.bat.
    set /a WARN_COUNT+=1
) else (
    echo [OK] Khong co xung dot dependencies ^(pip check OK^).
)

:check_tesseract
echo.
echo [4/6] Kiem tra Tesseract OCR ^(tuy chon, khong chan khoi dong^)...
set "TESS_EXE="
for /f "delims=" %%T in ('where tesseract 2^>nul') do (
    if not defined TESS_EXE set "TESS_EXE=%%T"
)
if not defined TESS_EXE if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set "TESS_EXE=C:\Program Files\Tesseract-OCR\tesseract.exe"
if not defined TESS_EXE if exist "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe" set "TESS_EXE=C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"

if not defined TESS_EXE (
    echo [CANH BAO] Chua tim thay Tesseract OCR. OCR anh se tat, phan tich van ban van hoat dong binh thuong.
    set /a WARN_COUNT+=1
) else (
    echo [OK] Tim thay Tesseract tai: "%TESS_EXE%"
    for /f "delims=" %%L in ('"%TESS_EXE%" --version 2^>nul') do (
        echo      %%L
        goto :tess_langs
    )
:tess_langs
    "%TESS_EXE%" --list-langs 2>nul | findstr /i "^vie$" >nul
    if errorlevel 1 (
        echo [CANH BAO] Thieu goi ngon ngu Tieng Viet ^(vie^) cho Tesseract.
        set /a WARN_COUNT+=1
    ) else (
        echo [OK] Co goi ngon ngu Tesseract: vie
    )
    "%TESS_EXE%" --list-langs 2>nul | findstr /i "^eng$" >nul
    if errorlevel 1 (
        echo [CANH BAO] Thieu goi ngon ngu Tieng Anh ^(eng^) cho Tesseract.
        set /a WARN_COUNT+=1
    ) else (
        echo [OK] Co goi ngon ngu Tesseract: eng
    )
)

echo.
echo [5/6] Kiem tra thu muc du lieu cuc bo...
set "DATA_DIR=%LOCALAPPDATA%\SmartVoucherAI"
echo      Thu muc du lieu: %DATA_DIR%
if exist "%DATA_DIR%\config.json" (
    echo [OK] Da co config.json
) else (
    echo [THONG TIN] Chua co config.json ^(se duoc tao tu dong khi mo app lan dau^).
)

echo.
echo [6/6] Kiem tra quyen ghidisk va ket noi co ban...
if not exist "%DATA_DIR%\logs" mkdir "%DATA_DIR%\logs" >nul 2>&1
echo ok>"%DATA_DIR%\logs\_write_test.tmp" 2>nul
if errorlevel 1 (
    echo [LOI] Khong ghi duoc vao %DATA_DIR%\logs
    set "HAS_ERROR=1"
) else (
    del /q "%DATA_DIR%\logs\_write_test.tmp" >nul 2>&1
    echo [OK] Quyen ghi %DATA_DIR% hop le.
)

echo.
echo ============================================================
if "%HAS_ERROR%"=="1" (
    echo [KET QUA] PHAT HIEN LOI MOI TRUONG. Vui long xem huong dan o tren.
    exit /b 1
)
if not "%WARN_COUNT%"=="0" (
    echo [KET QUA] SAN SANG CO CANH BAO ^(%WARN_COUNT% muc tuy chon^).
    exit /b 0
)
echo [KET QUA] TAT CA KIEM TRA WINDOWS DEU DAT!
exit /b 0
