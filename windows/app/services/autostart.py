"""Opt-in startup for current Windows user; no administrator needed."""
import os
import sys
import subprocess
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "SmartVoucherAI"

def enabled():
    if os.name != "nt": return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
    except OSError:
        return False

def set_enabled(value):
    if os.name != "nt": return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if value:
            args = [sys.executable]
            if not getattr(sys, "frozen", False):
                exe = Path(sys.executable)
                if exe.with_name("pythonw.exe").exists(): args[0] = str(exe.with_name("pythonw.exe"))
                args.append(str(Path(__file__).resolve().parents[2] / "main.py"))
            args.append("--background")
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(args))
        else:
            try: winreg.DeleteValue(key, NAME)
            except FileNotFoundError: pass
