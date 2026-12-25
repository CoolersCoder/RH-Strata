"""开机启动（HKCU Run）。"""
import os
import sys
import winreg

from rh_strata.paths import FROZEN

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "StrataLauncher"


def enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
        return True
    except OSError:
        return False


def set_enabled(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            if FROZEN:
                command = f'"{sys.executable}" --hidden'
            else:
                pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                command = f'"{pythonw}" -m rh_strata --hidden'
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)
        elif enabled():
            winreg.DeleteValue(k, RUN_NAME)
