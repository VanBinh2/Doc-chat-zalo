@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo Go cai dat moi truong ao va tep tam cua Smart Voucher AI V6...
if exist ".venv" rmdir /s /q ".venv"
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "*.spec" del /q "*.spec"
echo Da xoa moi truong ao. Du lieu nguoi dung tai %%LOCALAPPDATA%%\SmartVoucherAI duoc giu lai de tranh mat du lieu (xoa thu cong hoac trong app neu muon xoa han).
pause
