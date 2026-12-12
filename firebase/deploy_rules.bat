@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   TRIEN KHAI FIRESTORE RULES (FIREBASE SPARK) - V6.1
echo ============================================================
echo.

where firebase >nul 2>&1
if errorlevel 1 (
    echo [THONG TIN] Chua cai Firebase CLI ^(npm i -g firebase-tools^).
    echo             Ban khong bat buoc dung CLI: co the copy noi dung firebase\firestore.rules
    echo             va dan truc tiep vao Firebase Console -> Firestore Database -> Rules -> Publish.
    pause
    exit /b 1
)

if not exist ".firebaserc" (
    echo [CANH BAO] Chua co tep .firebaserc.
    set /p FB_PROJ="Nhap Firebase Project ID cua ban (de trong de huy): "
    if "%FB_PROJ%"=="" exit /b 0
    firebase use "%FB_PROJ%" --add
)

echo [1/1] Dang trien khai Firestore Security Rules & Indexes...
firebase deploy --only firestore:rules,firestore:indexes
if errorlevel 1 (
    echo [LOI] Trien khai that bai. Hay chay 'firebase login' truoc hoac dan truc tiep firestore.rules tren web.
    pause
    exit /b 2
)

echo [HOAN TAT] Da cap nhat Firestore Rules thanh cong!
pause
exit /b 0
