@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "HAS_ERROR=0"
echo ============================================================
echo   KIEM TRA MOI TRUONG ANDROID - SMART VOUCHER AI V6.1
echo ============================================================
echo.

echo [1/5] Kiem tra JAVA_HOME va JDK 17...
where java >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay java trong PATH. Can JDK 17 ^(Eclipse Temurin 17^).
    set "HAS_ERROR=1"
) else (
    java -version 2>&1 | findstr /C:"17." >nul
    if errorlevel 1 (
        echo [CANH BAO] Java mac dinh khong phai JDK 17. Gradle 8.9/AGP 8.7.3 hoat dong on dinh nhat voi JDK 17.
        java -version
    ) else (
        echo [OK] Da tim thay JDK 17.
    )
)
if defined JAVA_HOME (
    echo [OK] JAVA_HOME=%JAVA_HOME%
) else (
    echo [CANH BAO] Bien moi truong JAVA_HOME chua duoc dat.
)

echo.
echo [2/5] Kiem tra ANDROID_HOME / Android SDK Platform 35 & Build-Tools 35...
if not defined ANDROID_HOME if defined ANDROID_SDK_ROOT set "ANDROID_HOME=%ANDROID_SDK_ROOT%"
if not defined ANDROID_HOME if exist "%LOCALAPPDATA%\Android\Sdk" set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"

if not defined ANDROID_HOME (
    echo [LOI] Chua tim thay ANDROID_HOME hoac %LOCALAPPDATA%\Android\Sdk.
    set "HAS_ERROR=1"
) else (
    echo [OK] ANDROID_HOME=%ANDROID_HOME%
    if exist "%ANDROID_HOME%\platforms\android-35" (
        echo [OK] Co Android SDK Platform 35.
    ) else (
        echo [LOI] Thieu Android SDK Platform 35 ^(%ANDROID_HOME%\platforms\android-35^).
        set "HAS_ERROR=1"
    )
    if exist "%ANDROID_HOME%\build-tools\35.0.0" (
        echo [OK] Co Build-Tools 35.0.0.
    ) else (
        echo [CANH BAO] Chua thay Build-Tools 35.0.0 ^(co the dang dung ban moi hon trong SDK^).
    )
)

echo.
echo [3/5] Kiem tra ADB...
where adb >nul 2>&1
if errorlevel 1 (
    if exist "%ANDROID_HOME%\platform-tools\adb.exe" (
        echo [OK] Tim thay ADB tai %ANDROID_HOME%\platform-tools\adb.exe
    ) else (
        echo [CANH BAO] Khong tim thay adb.exe ^(chi anh huong khi cai APK qua USB^).
    )
) else (
    for /f "delims=" %%A in ('adb version 2^>nul') do (
        echo [OK] %%A
        goto :check_gradle
    )
)

:check_gradle
echo.
echo [4/5] Kiem tra Gradle Wrapper 8.9...
if exist "gradle\wrapper\gradle-wrapper.jar" (
    echo [OK] Co gradle\wrapper\gradle-wrapper.jar
) else (
    echo [CANH BAO] Chua co gradle-wrapper.jar. Chay android\setup_android.bat de khoi phuc.
    set "HAS_ERROR=1"
)
if exist "gradlew.bat" (
    echo [OK] Co gradlew.bat
) else (
    echo [LOI] Thieu gradlew.bat
    set "HAS_ERROR=1"
)

echo.
echo [5/5] Kiem tra local.properties...
if exist "local.properties" (
    echo [OK] Da co local.properties
) else (
    echo [THONG TIN] Chua co local.properties. Chay android\setup_android.bat de tu dong tao sdk.dir.
)

echo.
if "%HAS_ERROR%"=="1" (
    echo [KET QUA] Moi truong Android con thieu thanh phan bat buoc.
    exit /b 1
)
echo [KET QUA] Moi truong Android da san sang build APK V6.1!
exit /b 0
