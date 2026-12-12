@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Vui long chay install.bat truoc khi dong goi EXE.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import sys, PyInstaller, PySide6; sys.exit(0 if sys.version_info[:2]==(3,12) else 2)" >nul 2>&1
if errorlevel 1 (
    echo [LOI] Moi truong .venv chua san sang ^(can Python 3.12 + PyInstaller + PySide6^).
    echo       Hay chay windows\repair_dependencies.bat.
    pause
    exit /b 2
)

echo [1/3] Chay unit tests truoc khi dong goi...
".venv\Scripts\python.exe" -m unittest discover -s tests -p "test_*.py"
if errorlevel 1 (
    echo [LOI] Unit tests that bai. Huy dong goi de tranh tao ban build loi.
    pause
    exit /b 3
)

echo [2/3] Dong goi SmartVoucherAI-Windows.exe (V7.0) bang PyInstaller...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onefile ^
    --name "SmartVoucherAI-Windows" ^
    --paths "." ^
    --add-data "config.example.json;." ^
    --collect-submodules winrt ^
    --hidden-import keyring.backends.Windows ^
    main.py

if errorlevel 1 (
    echo [LOI] Dong goi PyInstaller that bai.
    pause
    exit /b 4
)

echo.
echo [OK] Da tao file EXE tai: windows\dist\SmartVoucherAI-Windows.exe
echo [3/3] Huong dan dong goi MSIX (can cho Windows Notification Listener):
echo       powershell -ExecutionPolicy Bypass -File msix\build_msix.ps1
pause
exit /b 0
