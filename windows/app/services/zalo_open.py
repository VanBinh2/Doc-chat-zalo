"""Open the local Zalo desktop app, without claiming a message deep link."""
import os
import subprocess
from pathlib import Path


def open_zalo():
    if os.name != 'nt':
        return False, 'Chỉ hỗ trợ Windows.'
    # Fixed script: no notification text is passed to PowerShell.
    script = "$p=Get-Process -Name Zalo -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1; if($p){$w=New-Object -ComObject WScript.Shell; if($w.AppActivate($p.Id)){exit 0}}; exit 1"
    try:
        if subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script], timeout=10, creationflags=0x08000000).returncode == 0:
            return True, 'Đã yêu cầu đưa Zalo lên trước.'
    except (OSError, subprocess.TimeoutExpired):
        pass
    for base in (os.environ.get('LOCALAPPDATA'), os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)')):
        if not base:
            continue
        for rel in ('Programs/Zalo/Zalo.exe','Zalo/Zalo.exe'):
            path = Path(base) / rel
            if path.is_file():
                try:
                    os.startfile(str(path))
                    return True, 'Đã yêu cầu mở Zalo Desktop.'
                except OSError:
                    continue
    return False, 'Không tìm thấy Zalo Desktop. Hãy mở Zalo thủ công.'


PROTOCOL = 'smartvoucher-open-zalo'


def register_toast_protocol():
    """Explicit opt-in, current user only; URI contents are never executed."""
    import sys
    if os.name != 'nt':
        return False, 'Chỉ hỗ trợ Windows.'
    import winreg
    args = [sys.executable]
    if not getattr(sys, 'frozen', False):
        args.append(str(Path(__file__).resolve().parents[2] / 'main.py'))
    command = subprocess.list2cmdline(args + ['--open-zalo']) + ' "%1"'
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, 'Software\\Classes\\' + PROTOCOL) as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:Smart Voucher Open Zalo')
            winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, 'Software\\Classes\\' + PROTOCOL + r'\shell\open\command') as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, command)
        return True, 'Đã đăng ký nút mở Zalo cho thông báo mới.'
    except OSError as exc:
        return False, str(exc)


def toast_protocol_available():
    if os.name != 'nt':
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\Classes\\' + PROTOCOL + r'\shell\open\command'):
            return True
    except OSError:
        return False
