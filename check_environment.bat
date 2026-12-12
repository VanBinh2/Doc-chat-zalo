@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   KIEM TRA MOI TRUONG TONG THE - SMART VOUCHER AI V7.0
echo ============================================================
echo.

call "%~dp0windows\check_environment.bat"
set "WIN_EC=%ERRORLEVEL%"
echo.

if exist "%~dp0android\check_environment.bat" (
    call "%~dp0android\check_environment.bat"
    set "AND_EC=%ERRORLEVEL%"
) else (
    set "AND_EC=0"
)

echo.
echo ============================================================
echo   TOM TAT KET QUA
echo   - Windows Desktop: Exit code %WIN_EC%
echo   - Android Build  : Exit code %AND_EC%
echo ============================================================
if not "%WIN_EC%"=="0" (
    pause
    exit /b %WIN_EC%
)
pause
exit /b 0
