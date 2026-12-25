"""控制器：长任务、状态轮询、自动升级。"""
import collections
import subprocess
import threading
import time
import traceback

from rh_strata import paths, settings
from rh_strata.app.tray import COLORS, TEXT, make_icon
from rh_strata.errors import LauncherError
from rh_strata.features import bench, catalog, connect, monitor
from rh_strata.strata import bootstrap, configs, control, server, updates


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
        self.warning = monitor.environment_warning()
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
        self.models = catalog.usable_models()

    def busy(self):
        return self.job is not None and not self.job.done

    def run(self, kind, title, fn):
        with self.lock:
            if self.busy():
                raise LauncherError(f"正在{self.job.title}，请等它结束")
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
    def setup(self):
        """首次运行：装好内置的 Strata。已经装过则跳过。"""
        bootstrap.ensure_data_dir()
        if control.is_installed():
            return

        def fn(job):
            bootstrap.ensure_control(job.lines.append)
            self.refresh_models()
            self.toast("准备完成，去「模型」页添加模型目录", "success")

        self.run("setup", "准备运行环境", fn)
    def start(self, name):
        model = next(m for m in self.models if m["name"] == name)

        def fn(job):
            self.failed_label = ""
            job.lines.append("启动服务进程…")
            proc, url = server.start_server(name)
            job.proc = proc
            job.lines.append(f"加载模型中… {url}")
            server.wait_ready(proc, url)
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
                server.stop_server()
                self.toast("模型已停止", "success")
            except Exception as e:
                self.toast(str(e), "error")
            finally:
                self.stopping = False

        threading.Thread(target=work, daemon=True).start()

    def check_updates(self, auto=False):
        def fn(job):
            job.lines.append("读取官方签名更新源…")
            self.updates = updates.check_update()
            self.checked_at = time.strftime("%m-%d %H:%M")
            job.lines.append(", ".join(self.updates) or "已是最新版本")
            if not self.updates:
                if not auto:
                    self.toast("已是最新版本", "success")
                return
            signature = ", ".join(self.updates)
            prefs = settings.load_settings()
            # 自动升级只在没有模型运行时做；同一版本失败过就不再自动重试
            if auto and prefs["auto_update"] and not server.find_servers() and prefs["failed_update"] != signature:
                job.title = "升级 Strata"
                job.kind = "upgrade"
                self._upgrade(job)
            elif auto:
                self.toast(f"Strata 有新版本: {signature}", "warning")

        self.run("check", "检查更新", fn)

    def upgrade(self):
        self.run("upgrade", "升级 Strata", self._upgrade)

    def _upgrade(self, job):
        running = server.find_servers()
        previous = running[0]["model"] if running else None
        signature = ", ".join(self.updates)
        done = threading.Event()

        def follow():                       # 把升级日志实时搬到界面
            offset = paths.UPDATE_LOG.stat().st_size if paths.UPDATE_LOG.exists() else 0
            while not done.wait(1):
                if paths.UPDATE_LOG.exists():
                    with open(paths.UPDATE_LOG, "rb") as f:
                        f.seek(offset)
                        chunk = f.read()
                        offset = f.tell()
                    job.lines.extend(x for x in chunk.decode("utf-8", "replace").splitlines() if "dsv41" not in x)

        threading.Thread(target=follow, daemon=True).start()
        try:
            server.stop_server()
            updates.upgrade()
            settings.save_settings(failed_update="")
            self.updates = []
            self.toast("升级完成", "success")
        except Exception:
            settings.save_settings(failed_update=signature)
            raise
        finally:
            done.set()
            self.refresh_models()
            if previous:
                proc, url = server.start_server(previous)
                server.wait_ready(proc, url)

    def rollback_engine(self):
        def fn(job):
            if server.find_servers():
                raise LauncherError("先停止模型再回退")
            code, text = control.cli("components", "rollback", timeout=600)
            job.lines.extend(text.splitlines())
            if code:
                raise LauncherError("回退失败: " + text[-300:])
            settings.save_settings(auto_update=False)
            self.toast("引擎已回退，同时关闭了自动升级", "success")

        self.run("write", "回退引擎", fn)

    def add_model(self, folder, build):
        def fn(job):
            job.lines.append(f"添加 {build['title']}（只写运行配置，不启动）…")
            code = control.script_stream("setup.py", catalog.add_args(folder, build), job.lines.append,
                                          lambda p: setattr(job, "proc", p))
            if job.cancelled:
                return
            if code:
                raise LauncherError(f"添加失败 (exit {code})，看输出")
            self.refresh_models()
            self.toast("已添加到模型列表", "success")

        self.run("add", f"添加模型 {build['title']}", fn)

    def _kill_job(self):
        if self.job.proc:
            subprocess.run(["taskkill", "/PID", str(self.job.proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=paths.NO_WINDOW)

    def cancel_job(self):
        if self.busy() and self.job.kind == "add":
            self.job.cancelled = True
            self._kill_job()

    def tune(self, name, mode):
        config = str(configs.config_path(name))

        def fn(job):
            server.stop_server()
            job.lines.append("调优会反复启动模型做对比，期间不要用显卡做别的事。")
            code = control.script_stream("strata.py", ["tune", "auto", config, "--mode", mode, "--use", "coding"],
                                          job.lines.append, lambda p: setattr(job, "proc", p))
            if code and not job.cancelled:
                raise LauncherError(f"调优结束但返回 {code}，看输出")
            if not job.cancelled:
                self.toast("调优完成", "success")

        self.run("tune", f"调优（{'快速' if mode == 'quick' else '深度'}）", fn)

    def bench(self):
        server = self.server
        if not server or self.state != "running":
            raise LauncherError("先启动一个模型")

        def fn(job):
            bench.bench(server["url"], server["model"], server["label"], job.lines.append)
            self.toast("测速完成", "success")

        self.run("bench", "测速", fn)

    def connect(self, harness, mode):
        server = self.server
        if not server:
            raise LauncherError("先启动一个模型，接入配置要用它的地址和名字")
        args = connect.connect_args(harness, server)
        args += {"preview": [], "check": ["--check"], "write": ["--write", "--yes", "--if-unchanged"]}[mode]

        def fn(job):
            code, text = control.cli(*args, timeout=900)
            job.lines.extend(text.splitlines())
            if code:
                raise LauncherError(f"{harness}: 命令返回 {code}，看输出")
            if mode == "write":
                self.toast(f"已写入 {harness} 配置（原文件已备份）", "success")

        verb = {"preview": "生成配置", "check": "检测", "write": "写入配置"}[mode]
        self.run("write" if mode == "write" else "connect", f"{verb} {harness}", fn)

    # ---------------- 轮询
    def poll(self):
        servers = server.find_servers()
        starting = self.busy() and self.job.kind == "start"
        if servers and not self.stopping:
            s = servers[0]
            health = server.health(s["url"])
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
                m = server.http(self.server["url"], "/metrics")
                live = m.get("live") or {}
                metrics = {"live": live, "totals": m.get("totals"), "requests": (m.get("requests") or [])[-12:][::-1],
                           "engine": m.get("engine") or {}}
            except (OSError, ValueError):
                pass
        self.metrics = metrics
        self.speed.append(round((metrics or {}).get("live", {}).get("tok_s") or 0, 1))
        try:
            self.gpu = monitor.gpu()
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
                # 一个模型都没有时不检查：否则会白下用不到的引擎
                if not self.busy() and self.models:
                    self.check_updates(auto=True)
            except Exception:
                traceback.print_exc()
            time.sleep(24 * 3600)
