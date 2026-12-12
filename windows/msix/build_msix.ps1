<#
.SYNOPSIS
Đóng gói SmartVoucherAI-Windows.exe thành gói MSIX có Package Identity để Windows cấp quyền userNotificationListener.
Yêu cầu: Windows 10/11 SDK (makeappx.exe, signtool.exe) đã cài trên máy phát triển.
#>

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$ExePath = Join-Path $Root "dist\SmartVoucherAI-Windows.exe"
if (!(Test-Path $ExePath)) {
    $ExePath = Join-Path $Root "dist\SmartVoucherAI_V6_Windows.exe"
}
if (!(Test-Path $ExePath)) {
    throw "Chưa tìm thấy SmartVoucherAI-Windows.exe hoặc SmartVoucherAI_V6_Windows.exe trong dist\. Vui lòng chạy build.bat trước."
}

$StageDir = Join-Path $Root "dist\msix_stage"
if (Test-Path $StageDir) { Remove-Item $StageDir -Recurse -Force }
New-Item -ItemType Directory -Path $StageDir | Out-Null
New-Item -ItemType Directory -Path (Join-Path $StageDir "assets") | Out-Null

try {
    Copy-Item $ExePath (Join-Path $StageDir "SmartVoucherAI-Windows.exe")
    Copy-Item (Join-Path $PSScriptRoot "AppxManifest.xml") (Join-Path $StageDir "AppxManifest.xml")
    foreach ($name in @("StoreLogo.png", "Square150x150Logo.png", "Square44x44Logo.png")) {
        $src = Join-Path $PSScriptRoot "assets\$name"
        if (!(Test-Path $src)) { throw "Missing asset: $src" }
        Copy-Item $src (Join-Path $StageDir "assets\$name")
    }

    $MakeAppx = Get-Command makeappx.exe -ErrorAction SilentlyContinue
    if (!$MakeAppx) {
        $SdkRoot = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
        if (Test-Path $SdkRoot) {
            $Found = Get-ChildItem -Path $SdkRoot -Filter "makeappx.exe" -Recurse -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -match "\\x64\\" } |
                Sort-Object FullName -Descending |
                Select-Object -First 1
            if ($Found) { $MakeAppx = $Found }
        }
    }

    if (!$MakeAppx) {
        Write-Warning "Chưa tìm thấy makeappx.exe (thuộc Windows SDK). Đã chuẩn bị sẵn thư mục $StageDir để bạn đóng gói bằng Windows SDK."
        exit 1
    }

    $OutMsix = Join-Path $Root "dist\SmartVoucherAI_V7_Windows.msix"
    $MakeAppxExe = if ($MakeAppx.Source) { $MakeAppx.Source } else { $MakeAppx.FullName }
    if (Test-Path $OutMsix) { Remove-Item $OutMsix -Force }
    & $MakeAppxExe pack /d $StageDir /p $OutMsix /o
    if ($LASTEXITCODE -ne 0 -or !(Test-Path $OutMsix) -or ((Get-Item $OutMsix).Length -le 0)) {
        throw "MakeAppx failed: $LASTEXITCODE"
    }

    Write-Host "[OK] Đã tạo gói MSIX tại $OutMsix ($((Get-Item $OutMsix).Length) bytes). Hãy ký bằng chứng chỉ trước khi cài đặt."
} finally {
    if ($OutMsix -and (Test-Path $OutMsix) -and (Test-Path $StageDir)) {
        Remove-Item $StageDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
