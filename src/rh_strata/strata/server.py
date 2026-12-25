"""推理服务进程：查找、启动、停止、健康检查。"""
import datetime
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.request

import psutil

from rh_strata.errors import LauncherError
from rh_strata.paths import LOG, LOG_DIR, NO_WINDOW, PORT, TAILSCALE
from rh_strata.settings import save_settings
from rh_strata.strata.configs import list_models, read_config, repair_config
from rh_strata.strata.control import control_dir

lock = threading.RLock()               # 启动 / 停止 / 升级互斥


def find_servers():
    """所有 Strata server.py 进程（包括从旧快捷方式启动的），只返回最外层。"""
    found = []
    for proc in psutil.process_iter(["name", "cmdline"]):
        name = (proc.info["name"] or "").lower()
        cmd = proc.info["cmdline"] or []
        if not name.startswith("python"):
            continue
        if not any(a.lower().replace("/", "\\").endswith("serve\\server.py") and "strata" in a.lower() for a in cmd):
            continue

        def arg(flag):
            return cmd[cmd.index(flag) + 1] if flag in cmd[:-1] else None

        cfg = read_config(arg("--config")) if arg("--config") else None
        host = arg("--host") or "127.0.0.1"
        found.append({"proc": proc, "model": cfg["model_name"] if cfg else "?",
                      "label": (cfg.get("display_name") or cfg["model_name"]) if cfg else "?",
                      "url": f"http://{host}:{arg('--port') or PORT}"})
    pids = {s["proc"].pid for s in found}
    top = []
    for s in found:
        try:
            if s["proc"].ppid() not in pids:
                top.append(s)
        except psutil.Error:
            pass
    return top


def health(url):
    try:
        with urllib.request.urlopen(url + "/health", timeout=3) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def is_ready(url):
    h = health(url)
    return bool(h and h.get("status") == "ok" and h.get("loaded", True))


def bind_ip(wait=60):
    """优先绑 Tailscale IP；没有就只绑本机（没有 API key，绝不绑 0.0.0.0）。"""
    if TAILSCALE.exists():
        end = time.time() + wait
        while True:
            out = subprocess.run([str(TAILSCALE), "ip", "-4"], capture_output=True, text=True,
                                 creationflags=NO_WINDOW).stdout.split()
            if out:
                return out[0]
            if time.time() > end:
                break
            time.sleep(5)
    return "127.0.0.1"


def port_free(host, port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex((host, port)) != 0


def stop_server():
    with lock:
        servers = find_servers()
        for s in servers:
            try:
                tree = s["proc"].children(recursive=True) + [s["proc"]]
            except psutil.Error:
                continue
            subprocess.run(["taskkill", "/PID", str(s["proc"].pid), "/T", "/F"], capture_output=True,
                           creationflags=NO_WINDOW)
            _, alive = psutil.wait_procs(tree, timeout=30)
            if alive:
                raise LauncherError(f"进程结束不掉: {[p.pid for p in alive]}")
        return len(servers)


def rotate_log():
    LOG_DIR.mkdir(exist_ok=True)
    if LOG.exists() and LOG.stat().st_size:
        stamp = datetime.datetime.fromtimestamp(LOG.stat().st_mtime).strftime("%Y%m%d-%H%M%S")
        shutil.move(str(LOG), str(LOG_DIR / f"strata-server-{stamp}.log"))
    for old in sorted(LOG_DIR.glob("strata-server-*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[30:]:
        old.unlink()


def start_server(model_name):
    """停掉当前模型再启动指定模型。返回 (Popen, url)，不等加载完成。"""
    with lock:
        model = next((m for m in list_models() if m["name"] == model_name), None)
        if not model:
            raise LauncherError(f"没有这个模型: {model_name}")
        if model["missing"]:
            raise LauncherError("模型文件缺失:\n" + "\n".join(model["missing"]))
        stop_server()
        host = bind_ip()
        end = time.time() + 30
        while not port_free(host, PORT):
            if time.time() > end:
                raise LauncherError(f"端口 {PORT} 被别的程序占用")
            time.sleep(1)
        repair_config(model["config"])
        control = control_dir()
        rotate_log()
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", STRATA_DEBUG="1")
        cmd = [str(control / "python" / "python.exe"), str(control / "serve" / "server.py"), "--engine", "strata",
               "--config", str(model["config"]), "--host", host, "--port", str(PORT), "--no-api-key"]
        with open(LOG, "ab") as out:
            proc = subprocess.Popen(cmd, cwd=control, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        save_settings(last_model=model_name)
        return proc, f"http://{host}:{PORT}"


def wait_ready(proc, url, timeout=900):
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            raise LauncherError(f"服务启动失败 (exit {proc.returncode})，看日志:\n{LOG}")
        if is_ready(url):
            return
        time.sleep(2)
    raise LauncherError("加载超时")


def http(url, path, body=None, timeout=5):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url + path, data, {"Content-Type": "application/json"} if body is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)
