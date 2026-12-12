@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Chua co moi truong ao .venv. Vui long chay install.bat truoc.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import sys, PySide6; sys.exit(0 if sys.version_info[:2]==(3,12) else 2)" >nul 2>&1
if errorlevel 2 (
    echo [LOI] .venv khong dung Python 3.12. Hay chay windows\repair_dependencies.bat.
    pause
    exit /b 2
)
if errorlevel 1 (
    echo [LOI] Thieu thu vien giao dien PySide6 hoac dependencies chua day du.
    echo       Hay chay windows\repair_dependencies.bat de khoi phuc.
    pause
    exit /b 3
)

start "" ".venv\Scripts\pythonw.exe" main.py
if errorlevel 1 (
    echo [CANH BAO] Khong chay duoc pythonw.exe, dang chuyen sang che do console...
    ".venv\Scripts\python.exe" main.py
    if errorlevel 1 (
        echo [LOI] Ung dung dung voi ma loi %ERRORLEVEL%. Kiem tra %LOCALAPPDATA%\SmartVoucherAI\logs\app.log
        pause
        exit /b %ERRORLEVEL%
    )
)
exit /b 0
