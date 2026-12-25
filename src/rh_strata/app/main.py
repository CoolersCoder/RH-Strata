"""程序入口：单实例、窗口、托盘。关窗只是缩到托盘。--hidden 启动时不弹窗。"""
import ctypes
import sys
import threading
import time
import traceback
import webbrowser
import winreg

import webview

from rh_strata import paths
from rh_strata.app import tray as tray_icon
from rh_strata.app.api import Api
from rh_strata.app.controller import Controller

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/#download-section"
WEBVIEW2_KEY = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def webview_installed():
    """Windows 11 自带；部分 Windows 10 没有。"""
    for hive, root in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
                       (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(hive, f"{root}\\{WEBVIEW2_KEY}") as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def main():
    log = open(paths.LAUNCHER / "launcher.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log
    if paths.FROZEN:         # PyInstaller 设的 DLL 目录会被子进程继承，Strata 的 Python 和引擎会加载错 DLL
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, "StrataConsole")
    already = ctypes.get_last_error() == 183
    show_event = kernel32.CreateEventW(None, False, False, "StrataConsoleShow")
    if already:                             # 第二次双击：让已有窗口弹出来
        kernel32.SetEvent(show_event)
        return

    if not webview_installed():
        ctypes.windll.user32.MessageBoxW(None, "需要 Microsoft WebView2 运行时。\n点「确定」打开下载页，装好后重新运行本程序。",
                                         "Strata 控制台", 0x40)
        webbrowser.open(WEBVIEW2_URL)
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Strata.Console")
    ctl = Controller()
    api = Api(ctl)
    window = webview.create_window("Strata 控制台", (paths.RESOURCES / "web" / "index.html").as_uri(), js_api=api, width=1180,
                                   height=780, min_size=(900, 620), background_color="#0f172a",
                                   hidden="--hidden" in sys.argv)
    api._window = window
    quitting = threading.Event()

    def on_closing():
        if not quitting.is_set():
            window.hide()
            return False

    window.events.closing += on_closing

    def show(*_):
        window.show()
        window.restore()

    def quit_app(*_):
        quitting.set()
        tray.stop()
        window.destroy()

    tray = ctl.tray = tray_icon.create(ctl, show, quit_app)
    tray.run_detached()

    def wait_show():
        while not quitting.is_set():
            if kernel32.WaitForSingleObject(show_event, 1000) == 0:
                show()

    def background():
        ctl.setup()
        for target in (ctl.poll_loop, ctl.update_loop, wait_show):
            threading.Thread(target=target, daemon=True).start()
        print(time.strftime("%F %T"), "console started", flush=True)

    webview.start(background, icon=str(paths.RESOURCES / "strata.ico"))


def run():
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
