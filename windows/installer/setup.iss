[Setup]
AppId=SmartVoucherAI.V7.Desktop
AppName=Smart Voucher AI
AppVersion=7.0.1
DefaultDirName={localappdata}\Programs\SmartVoucherAI
DefaultGroupName=Smart Voucher AI
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=SmartVoucherAI_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "..\dist\SmartVoucherAI-Windows.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\Smart Voucher AI"; Filename: "{app}\SmartVoucherAI-Windows.exe"
Name: "{autodesktop}\Smart Voucher AI"; Filename: "{app}\SmartVoucherAI-Windows.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"
[Run]
Filename: "{app}\SmartVoucherAI-Windows.exe"; Description: "Open Smart Voucher AI"; Flags: nowait postinstall skipifsilent
