"""页面能调用的函数。"""
import os
import subprocess
import traceback
import webbrowser

import webview

from rh_strata import __version__, paths, settings
from rh_strata.app import autostart
from rh_strata.app.tray import TEXT
from rh_strata.errors import LauncherError
from rh_strata.features import bench, catalog, config, connect, monitor
from rh_strata.strata import configs, control, server, updates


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
        prefs = settings.load_settings()
        return self._wrap(lambda: {
            "state": c.state, "stateText": TEXT[c.state], "server": c.server, "gpu": c.gpu, "metrics": c.metrics,
            "speed": list(c.speed), "job": c.job.view() if c.job else None, "toasts": list(c.toasts),
            "models": c.models, "updates": c.updates, "checkedAt": c.checked_at, "lastModel": prefs["last_model"],
            "autoUpdate": prefs["auto_update"], "autostart": autostart.enabled(),
            "ready": control.is_installed(), "warning": c.warning,
            "versions": {"engine": updates.engine_version(),
                         "control": control.control_dir().name if control.is_installed() else "-", "app": __version__},
        })

    def setup(self):
        return self._wrap(self._c.setup)

    def start(self, name):
        return self._wrap(lambda: self._c.start(name))

    def stop(self):
        return self._wrap(self._c.stop)

    def memory(self, action):
        """卸载/加载显存里的模型，服务进程不退。"""
        def fn():
            if action not in ("load", "unload") or not self._c.server:
                raise LauncherError("没有运行中的模型")
            server.http(self._c.server["url"], f"/{action}", {}, timeout=300)
        return self._wrap(fn)

    def config(self, name):
        return self._wrap(lambda: config.config_tool(name, "view"))

    def save_config(self, name, changes, restart):
        def fn():
            if self._c.busy():
                raise LauncherError("有任务在跑，稍后再保存")
            config.config_tool(name, "set", changes)
            self._c.refresh_models()
            if restart:
                server.stop_server()
                self._c.start(name)
        return self._wrap(fn)

    def restore_config(self, name):
        def fn():
            config.config_tool(name, "restore")
            self._c.refresh_models()
        return self._wrap(fn)

    def dirs(self):
        return self._wrap(catalog.model_dirs)

    def add_dir(self):
        def fn():
            picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
            dirs = catalog.model_dirs()
            if picked and picked[0] not in dirs:
                dirs.append(picked[0])
                settings.save_settings(model_dirs=dirs)
            return dirs
        return self._wrap(fn)

    def remove_dir(self, folder):
        def fn():
            dirs = [d for d in catalog.model_dirs() if d != folder]
            settings.save_settings(model_dirs=dirs)
            return dirs
        return self._wrap(fn)

    def scan(self, folder):
        return self._wrap(lambda: catalog.scan(folder))

    def add_model(self, folder, build):
        return self._wrap(lambda: self._c.add_model(folder, build))

    def cancel_job(self):
        return self._wrap(self._c.cancel_job)

    def remove_model(self, name):
        def fn():
            catalog.remove_model(name)
            self._c.refresh_models()
        return self._wrap(fn)

    def tune_info(self, name):
        def fn():
            path = str(configs.config_path(name))
            return control.cli("presets", "effective", path)[1] + "\n\n" + control.cli("presets", "list")[1]
        return self._wrap(fn)

    def tune_plan(self, name, mode):
        return self._wrap(lambda: control.cli("tune", "auto", str(configs.config_path(name)), "--mode", mode,
                                               "--use", "coding", "--plan")[1])

    def tune_start(self, name, mode):
        return self._wrap(lambda: self._c.tune(name, "thorough" if mode == "thorough" else "quick"))

    def tune_reset(self, name):
        return self._wrap(lambda: control.cli("presets", "off", str(configs.config_path(name)))[1])

    def connect(self, harness, mode):
        return self._wrap(lambda: self._c.connect(harness, mode))

    def snippets(self):
        s = self._c.server
        return self._wrap(lambda: {"harnesses": connect.HARNESSES,
                                   "items": connect.snippets(s["url"], s["model"]) if s else {}})

    def bench(self):
        return self._wrap(self._c.bench)

    def bench_history(self):
        return self._wrap(bench.bench_history)

    def log(self, offset):
        return self._wrap(lambda: monitor.read_log(int(offset)))

    def check_updates(self):
        return self._wrap(self._c.check_updates)

    def upgrade(self):
        return self._wrap(self._c.upgrade)

    def rollback_engine(self):
        return self._wrap(self._c.rollback_engine)

    def setting(self, key, value):
        def fn():
            if key == "autostart":
                autostart.set_enabled(bool(value))
            elif key == "auto_update":
                settings.save_settings(auto_update=bool(value))
        return self._wrap(fn)

    def copy(self, text):
        return self._wrap(lambda: subprocess.run("clip", input=text.encode("utf-16"), creationflags=paths.NO_WINDOW,
                                                 check=True) and None)

    def open(self, what):
        def fn():
            if what == "chat" and self._c.server:
                webbrowser.open(self._c.server["url"])
            elif what == "logs":
                paths.LOG_DIR.mkdir(exist_ok=True)
                os.startfile(paths.HOME)
            elif what == "scanlog":
                paths.SCAN_LOG.touch()
                os.startfile(paths.SCAN_LOG)
            elif what == "github":
                webbrowser.open("https://github.com/Niko1221/Strata")
        return self._wrap(fn)
