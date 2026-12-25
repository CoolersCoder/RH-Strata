"""Strata 控制台：一个窗口 + 一个托盘图标。关窗只是缩到托盘。  --hidden 启动时不弹窗。"""
import collections
import ctypes
import os
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
import winreg

import pystray
import webview
from PIL import Image, ImageDraw

import features
import strata_core as core

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "StrataLauncher"
COLORS = {"stopped": "#8b98ad", "loading": "#f2b01e", "running": "#22c55e", "failed": "#ef4444", "busy": "#3987e5"}
TEXT = {"stopped": "已停止", "loading": "加载中", "running": "运行中", "failed": "启动失败", "busy": "处理中"}


def make_icon(color):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=16, fill="#0f172a")
    for i, w in enumerate((40, 30, 36)):        # 三层 = strata
        y = 15 + i * 13
        d.rounded_rectangle((12, y, 12 + w, y + 8), radius=4, fill=color)
    return img


class Job:
    """同一时间只跑一个长任务；停止按钮永远可用。"""

    def __init__(self, kind, title):
        self.kind, self.title = kind, title
        self.lines = collections.deque(maxlen=300)
        self.done, self.ok, self.cancelled = False, False, False
        self.proc = None

    def view(self):
        return {"kind": self.kind, "title": self.title, "lines": list(self.lines), "done": self.done, "ok": self.ok,
                "cancellable": self.kind in ("add", "tune") and not self.done}


class Controller:
    def __init__(self):
        self.lock = threading.Lock()
        self.job = None
        self.server = None          # {model,label,url,ctx,loaded}
        self.state, self.failed_label = "stopped", ""
        self.stopping = False
        self.gpu, self.metrics = None, None
        self.speed = collections.deque([0] * 120, maxlen=120)
        self.updates, self.checked_at = [], ""
        self.toasts = collections.deque(maxlen=5)
        self.toast_id = 0
        self.models = []
        self.tray = None
        self.refresh_models()

    # ---------------- 基础
    def toast(self, text, level="info"):
        self.toast_id += 1
        self.toasts.append({"id": self.toast_id, "text": text[:600], "level": level})
        print(time.strftime("%F %T"), level, text, flush=True)
        if self.tray and level != "info":
            try:
                self.tray.notify(text[:250], "Strata")
            except Exception:
                traceback.print_exc()

    def refresh_models(self):
        self.models = features.usable_models()

    def busy(self):
        return self.job is not None and not self.job.done

    def run(self, kind, title, fn):
        with self.lock:
            if self.busy():
                raise core.LauncherError(f"正在{self.job.title}，请等它结束")
            job = self.job = Job(kind, title)

        def work():
            try:
                fn(job)
                job.ok = not job.cancelled
            except Exception as e:
                if not job.cancelled:
                    traceback.print_exc()
                    job.lines.append(str(e))
                    if kind == "start":
                        self.failed_label = title
                    self.toast(str(e), "error")
            finally:
                job.done = True

        threading.Thread(target=work, daemon=True).start()

    # ---------------- 动作
    def start(self, name):
        model = next(m for m in self.models if m["name"] == name)

        def fn(job):
            self.failed_label = ""
            job.lines.append("启动服务进程…")
            proc, url = core.start_server(name)
            job.proc = proc
            job.lines.append(f"加载模型中… {url}")
            core.wait_ready(proc, url)
            self.toast(f"{model['label']} 就绪", "success")

        self.run("start", f"启动 {model['label']}", fn)

    def stop(self):
        """停止模型。加载中也能停。"""
        if self.busy():
            if self.job.kind in ("start", "tune"):
                self.job.cancelled = True
            if self.job.kind == "tune":
                self._kill_job()
        self.failed_label = ""

        def work():
            self.stopping = True
            try:
                core.stop_server()
                self.toast("模型已停止", "success")
            except Exception as e:
                self.toast(str(e), "error")
            finally:
                self.stopping = False

        threading.Thread(target=work, daemon=True).start()

    def check_updates(self, auto=False):
        def fn(job):
            job.lines.append("读取官方签名更新源…")
            self.updates = core.check_update()
            self.checked_at = time.strftime("%m-%d %H:%M")
            job.lines.append(", ".join(self.updates) or "已是最新版本")
            if not self.updates:
                if not auto:
                    self.toast("已是最新版本", "success")
                return
            signature = ", ".join(self.updates)
            settings = core.load_settings()
            # 自动升级只在没有模型运行时做；同一版本失败过就不再自动重试
            if auto and settings["auto_update"] and not core.find_servers() and settings["failed_update"] != signature:
                job.title = "升级 Strata"
                job.kind = "upgrade"
                self._upgrade(job)
            elif auto:
                self.toast(f"Strata 有新版本: {signature}", "warning")

        self.run("check", "检查更新", fn)

    def upgrade(self):
        self.run("upgrade", "升级 Strata", self._upgrade)

    def _upgrade(self, job):
        running = core.find_servers()
        previous = running[0]["model"] if running else None
        signature = ", ".join(self.updates)
        done = threading.Event()

        def follow():                       # 把升级日志实时搬到界面
            offset = core.UPDATE_LOG.stat().st_size if core.UPDATE_LOG.exists() else 0
            while not done.wait(1):
                if core.UPDATE_LOG.exists():
                    with open(core.UPDATE_LOG, "rb") as f:
                        f.seek(offset)
                        chunk = f.read()
                        offset = f.tell()
                    job.lines.extend(x for x in chunk.decode("utf-8", "replace").splitlines() if "dsv41" not in x)

        threading.Thread(target=follow, daemon=True).start()
        try:
            core.stop_server()
            core.upgrade()
            core.save_settings(failed_update="")
            self.updates = []
            self.toast("升级完成", "success")
        except Exception:
            core.save_settings(failed_update=signature)
            raise
        finally:
            done.set()
            self.refresh_models()
            if previous:
                proc, url = core.start_server(previous)
                core.wait_ready(proc, url)

    def rollback_engine(self):
        def fn(job):
            if core.find_servers():
                raise core.LauncherError("先停止模型再回退")
            code, text = features.cli("components", "rollback", timeout=600)
            job.lines.extend(text.splitlines())
            if code:
                raise core.LauncherError("回退失败: " + text[-300:])
            core.save_settings(auto_update=False)
            self.toast("引擎已回退，同时关闭了自动升级", "success")

        self.run("write", "回退引擎", fn)

    def add_model(self, folder, build):
        def fn(job):
            job.lines.append(f"添加 {build['title']}（只写运行配置，不启动）…")
            code = features.script_stream("setup.py", features.add_args(folder, build), job.lines.append,
                                          lambda p: setattr(job, "proc", p))
            if job.cancelled:
                return
            if code:
                raise core.LauncherError(f"添加失败 (exit {code})，看输出")
            self.refresh_models()
            self.toast("已添加到模型列表", "success")

        self.run("add", f"添加模型 {build['title']}", fn)

    def _kill_job(self):
        if self.job.proc:
            subprocess.run(["taskkill", "/PID", str(self.job.proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=core.NO_WINDOW)

    def cancel_job(self):
        if self.busy() and self.job.kind == "add":
            self.job.cancelled = True
            self._kill_job()

    def tune(self, name, mode):
        config = str(features.config_path(name))

        def fn(job):
            core.stop_server()
            job.lines.append("调优会反复启动模型做对比，期间不要用显卡做别的事。")
            code = features.script_stream("strata.py", ["tune", "auto", config, "--mode", mode, "--use", "coding"],
                                          job.lines.append, lambda p: setattr(job, "proc", p))
            if code and not job.cancelled:
                raise core.LauncherError(f"调优结束但返回 {code}，看输出")
            if not job.cancelled:
                self.toast("调优完成", "success")

        self.run("tune", f"调优（{'快速' if mode == 'quick' else '深度'}）", fn)

    def bench(self):
        server = self.server
        if not server or self.state != "running":
            raise core.LauncherError("先启动一个模型")

        def fn(job):
            features.bench(server["url"], server["model"], server["label"], job.lines.append)
            self.toast("测速完成", "success")

        self.run("bench", "测速", fn)

    def connect(self, harness, mode):
        server = self.server
        if not server:
            raise core.LauncherError("先启动一个模型，接入配置要用它的地址和名字")
        args = features.connect_args(harness, server)
        args += {"preview": [], "check": ["--check"], "write": ["--write", "--yes", "--if-unchanged"]}[mode]

        def fn(job):
            code, text = features.cli(*args, timeout=900)
            job.lines.extend(text.splitlines())
            if code:
                raise core.LauncherError(f"{harness}: 命令返回 {code}，看输出")
            if mode == "write":
                self.toast(f"已写入 {harness} 配置（原文件已备份）", "success")

        verb = {"preview": "生成配置", "check": "检测", "write": "写入配置"}[mode]
        self.run("write" if mode == "write" else "connect", f"{verb} {harness}", fn)

    # ---------------- 轮询
    def poll(self):
        servers = core.find_servers()
        starting = self.busy() and self.job.kind == "start"
        if servers and not self.stopping:
            s = servers[0]
            health = core.health(s["url"])
            ready = bool(health and health.get("status") == "ok")
            self.server = {"model": s["model"], "label": s["label"], "url": s["url"],
                           "ctx": (health or {}).get("max_context"), "loaded": (health or {}).get("loaded", True)}
            state = "running" if ready and not (starting and not self.server["loaded"]) else "loading"
            self.failed_label = ""
        else:
            if self.state == "running" and not self.stopping and not self.busy():
                self.toast(f"{self.server['label']} 意外退出，看日志", "error")
            self.server = None
            state = "failed" if self.failed_label else "loading" if starting else "stopped"
        if self.busy() and self.job.kind in ("tune", "upgrade"):
            state = "busy"
        changed = state != self.state
        self.state = state

        metrics = None
        if state == "running":
            try:
                m = features.http(self.server["url"], "/metrics")
                live = m.get("live") or {}
                metrics = {"live": live, "totals": m.get("totals"), "requests": (m.get("requests") or [])[-12:][::-1],
                           "engine": m.get("engine") or {}}
            except (OSError, ValueError):
                pass
        self.metrics = metrics
        self.speed.append(round((metrics or {}).get("live", {}).get("tok_s") or 0, 1))
        try:
            self.gpu = features.gpu()
        except Exception:
            self.gpu = None
        if changed and self.tray:
            self.tray.icon = make_icon(COLORS[state])
            self.tray.title = f"Strata {TEXT[state]} {self.server['label'] if self.server else ''}"[:120]
            self.tray.update_menu()

    def poll_loop(self):
        ticks = 0
        while True:
            try:
                ticks += 1
                if ticks % 10 == 0 and not self.busy():     # 文件被删/移走时列表跟着变
                    self.refresh_models()
                self.poll()
            except Exception:
                traceback.print_exc()
            time.sleep(1)

    def update_loop(self):
        time.sleep(20)
        while True:
            try:
                if not self.busy():
                    self.check_updates(auto=True)
            except Exception:
                traceback.print_exc()
            time.sleep(24 * 3600)


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
        return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            if core.FROZEN:
                command = f'"{sys.executable}" --hidden'
            else:
                pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                command = f'"{pythonw}" "{os.path.abspath(__file__)}" --hidden'
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)
        elif autostart_enabled():
            winreg.DeleteValue(k, RUN_NAME)


class Api:
    """页面能调用的函数。返回 {ok, data|error}。"""

    def __init__(self, ctl):
        self._c = ctl

    def _wrap(self, fn):
        try:
            return {"ok": True, "data": fn()}
        except Exception as e:
            traceback.print_exc()
            return {"ok": False, "error": str(e)}

    def snapshot(self):
        c = self._c
        settings = core.load_settings()
        return self._wrap(lambda: {
            "state": c.state, "stateText": TEXT[c.state], "server": c.server, "gpu": c.gpu, "metrics": c.metrics,
            "speed": list(c.speed), "job": c.job.view() if c.job else None, "toasts": list(c.toasts),
            "models": c.models, "updates": c.updates, "checkedAt": c.checked_at, "lastModel": settings["last_model"],
            "autoUpdate": settings["auto_update"], "autostart": autostart_enabled(),
            "versions": {"engine": features.engine_version(), "control": core.control_dir().name, "app": core.VERSION},
        })

    def start(self, name):
        return self._wrap(lambda: self._c.start(name))

    def stop(self):
        return self._wrap(self._c.stop)

    def memory(self, action):
        """卸载/加载显存里的模型，服务进程不退。"""
        def fn():
            if action not in ("load", "unload") or not self._c.server:
                raise core.LauncherError("没有运行中的模型")
            features.http(self._c.server["url"], f"/{action}", {}, timeout=300)
        return self._wrap(fn)

    def config(self, name):
        return self._wrap(lambda: features.config_tool(name, "view"))

    def save_config(self, name, changes, restart):
        def fn():
            if self._c.busy():
                raise core.LauncherError("有任务在跑，稍后再保存")
            features.config_tool(name, "set", changes)
            self._c.refresh_models()
            if restart:
                core.stop_server()
                self._c.start(name)
        return self._wrap(fn)

    def restore_config(self, name):
        def fn():
            features.config_tool(name, "restore")
            self._c.refresh_models()
        return self._wrap(fn)

    def dirs(self):
        return self._wrap(features.model_dirs)

    def add_dir(self):
        def fn():
            picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
            dirs = features.model_dirs()
            if picked and picked[0] not in dirs:
                dirs.append(picked[0])
                core.save_settings(model_dirs=dirs)
            return dirs
        return self._wrap(fn)

    def remove_dir(self, folder):
        def fn():
            dirs = [d for d in features.model_dirs() if d != folder]
            core.save_settings(model_dirs=dirs)
            return dirs
        return self._wrap(fn)

    def scan(self, folder):
        return self._wrap(lambda: features.scan(folder))

    def add_model(self, folder, build):
        return self._wrap(lambda: self._c.add_model(folder, build))

    def cancel_job(self):
        return self._wrap(self._c.cancel_job)

    def remove_model(self, name):
        def fn():
            features.remove_model(name)
            self._c.refresh_models()
        return self._wrap(fn)

    def tune_info(self, name):
        def fn():
            path = str(features.config_path(name))
            return features.cli("presets", "effective", path)[1] + "\n\n" + features.cli("presets", "list")[1]
        return self._wrap(fn)

    def tune_plan(self, name, mode):
        return self._wrap(lambda: features.cli("tune", "auto", str(features.config_path(name)), "--mode", mode,
                                               "--use", "coding", "--plan")[1])

    def tune_start(self, name, mode):
        return self._wrap(lambda: self._c.tune(name, "thorough" if mode == "thorough" else "quick"))

    def tune_reset(self, name):
        return self._wrap(lambda: features.cli("presets", "off", str(features.config_path(name)))[1])

    def connect(self, harness, mode):
        return self._wrap(lambda: self._c.connect(harness, mode))

    def snippets(self):
        s = self._c.server
        return self._wrap(lambda: {"harnesses": features.HARNESSES,
                                   "items": features.snippets(s["url"], s["model"]) if s else {}})

    def bench(self):
        return self._wrap(self._c.bench)

    def bench_history(self):
        return self._wrap(features.bench_history)

    def log(self, offset):
        return self._wrap(lambda: features.read_log(int(offset)))

    def check_updates(self):
        return self._wrap(self._c.check_updates)

    def upgrade(self):
        return self._wrap(self._c.upgrade)

    def rollback_engine(self):
        return self._wrap(self._c.rollback_engine)

    def setting(self, key, value):
        def fn():
            if key == "autostart":
                set_autostart(bool(value))
            elif key == "auto_update":
                core.save_settings(auto_update=bool(value))
        return self._wrap(fn)

    def copy(self, text):
        return self._wrap(lambda: subprocess.run("clip", input=text.encode("utf-16"), creationflags=core.NO_WINDOW,
                                                 check=True) and None)

    def open(self, what):
        def fn():
            if what == "chat" and self._c.server:
                webbrowser.open(self._c.server["url"])
            elif what == "logs":
                core.LOG_DIR.mkdir(exist_ok=True)
                os.startfile(core.HOME)
            elif what == "scanlog":
                features.SCAN_LOG.touch()
                os.startfile(features.SCAN_LOG)
            elif what == "github":
                webbrowser.open("https://github.com/Niko1221/Strata")
        return self._wrap(fn)


def main():
    log = open(core.LAUNCHER / "launcher.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log
    if core.FROZEN:         # PyInstaller 设的 DLL 目录会被子进程继承，Strata 的 Python 和引擎会加载错 DLL
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, "StrataConsole")
    already = ctypes.get_last_error() == 183
    show_event = kernel32.CreateEventW(None, False, False, "StrataConsoleShow")
    if already:                             # 第二次双击：让已有窗口弹出来
        kernel32.SetEvent(show_event)
        return

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Strata.Console")
    ctl = Controller()
    api = Api(ctl)
    window = webview.create_window("Strata 控制台", (core.RES / "ui" / "index.html").as_uri(), js_api=api, width=1180,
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

    def guard(fn):
        def act(*_):
            try:
                fn()
            except Exception as e:
                ctl.toast(str(e), "error")
        return act

    def menu():
        yield pystray.MenuItem("打开控制台", show, default=True)
        yield pystray.MenuItem(TEXT[ctl.state] + (f" · {ctl.server['label']}" if ctl.server else ""), None, enabled=False)
        yield pystray.Menu.SEPARATOR
        for m in ctl.models:
            yield pystray.MenuItem(m["label"], guard(lambda n=m["name"]: ctl.start(n)), radio=True,
                                   checked=lambda _, n=m["name"]: bool(ctl.server) and ctl.server["model"] == n,
                                   enabled=not m["missing"])
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem("停止模型", guard(ctl.stop))
        yield pystray.MenuItem("退出（模型继续运行）", quit_app)

    tray = ctl.tray = pystray.Icon("strata", make_icon(COLORS["stopped"]), "Strata", pystray.Menu(menu))
    tray.run_detached()

    def wait_show():
        while not quitting.is_set():
            if kernel32.WaitForSingleObject(show_event, 1000) == 0:
                show()

    def background():
        for target in (ctl.poll_loop, ctl.update_loop, wait_show):
            threading.Thread(target=target, daemon=True).start()
        print(time.strftime("%F %T"), "console started", flush=True)

    webview.start(background, icon=str(core.RES / "strata.ico"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
