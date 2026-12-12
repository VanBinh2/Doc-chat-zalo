@rem Gradle Wrapper Launcher cho Smart Voucher AI V6 (Gradle 8.9)
@echo off
setlocal
set DIRNAME=%~dp0
if "%DIRNAME%" == "" set DIRNAME=.

set WRAPPER_JAR=%DIRNAME%gradle\wrapper\gradle-wrapper.jar
if not exist "%WRAPPER_JAR%" (
    echo [Smart Voucher AI] Chua co gradle-wrapper.jar, dang khoi tao tu ban phan phoi Gradle 8.9 chinh thuc...
    call "%DIRNAME%prepare-gradle.bat"
    if errorlevel 1 exit /b 1
)

if defined JAVA_HOME (
    set JAVA_EXE=%JAVA_HOME%\bin\java.exe
) else (
    set JAVA_EXE=java.exe
)

"%JAVA_EXE%" %DEFAULT_JVM_OPTS% %JAVA_OPTS% %GRADLE_OPTS% -classpath "%WRAPPER_JAR%" org.gradle.wrapper.GradleWrapperMain %*
exit /b %errorlevel%
