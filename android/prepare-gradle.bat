@echo off
setlocal
cd /d "%~dp0"
if exist "gradle\wrapper\gradle-wrapper.jar" exit /b 0
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $d=Join-Path $env:LOCALAPPDATA 'SmartVoucherGradle'; New-Item -ItemType Directory -Force $d | Out-Null; $z=Join-Path $d 'gradle-8.9-bin.zip'; if (!(Test-Path (Join-Path $d 'gradle-8.9\bin\gradle.bat'))) { Invoke-WebRequest 'https://services.gradle.org/distributions/gradle-8.9-bin.zip' -OutFile $z; $expected=(Invoke-RestMethod 'https://services.gradle.org/distributions/gradle-8.9-bin.zip.sha256').Trim(); if ((Get-FileHash $z -Algorithm SHA256).Hash.ToLower() -ne $expected.ToLower()) { throw 'Checksum mismatch' }; Expand-Archive $z $d -Force; Remove-Item $z }; & (Join-Path $d 'gradle-8.9\bin\gradle.bat') wrapper --gradle-version 8.9; exit $LASTEXITCODE"
exit /b %errorlevel%
