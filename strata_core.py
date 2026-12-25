"""Strata 启动器核心：找模型、启停服务、升级。托盘和命令行共用。

命令行: python strata_core.py list | start <名称片段> | stop | status | check | upgrade
"""
import datetime
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import psutil

APPDATA = Path(os.environ["LOCALAPPDATA"]) / "Strata"
COMPONENTS = APPDATA / "components"
CONTROL_ROOT = COMPONENTS / "control"
INSTALL = APPDATA / "install"          # 稳定目录：任何版本的 Strata 都会读这里的配置
VERSION = "1.0.0"
FROZEN = getattr(sys, "frozen", False)
RES = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parent     # 界面、图标、cfgtool.py 所在


def _data_home():
    """Strata 的数据目录（模型、日志）：桌面版记在 app-settings.json 里，否则 Documents\\Strata。"""
    try:
        folder = json.loads((APPDATA / "app-settings.json").read_text(encoding="utf-8-sig"))["data_dir"]
        if Path(folder).is_dir():
            return Path(folder)
    except (OSError, ValueError, KeyError):
        pass
    return Path.home() / "Documents" / "Strata"


HOME = _data_home()
LAUNCHER = HOME / "launcher"                       # 本程序的设置、日志、备份
LAUNCHER.mkdir(parents=True, exist_ok=True)
LOG = HOME / "strata-server.log"
LOG_DIR = HOME / "logs"
UPDATE_LOG = LAUNCHER / "update.log"
BACKUP_DIR = LAUNCHER / "config-backup"
SETTINGS = LAUNCHER / "settings.json"
TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")
PORT = 8080
NO_WINDOW = subprocess.CREATE_NO_WINDOW

lock = threading.RLock()               # 启动 / 停止 / 升级互斥


class LauncherError(Exception):
    pass


# ---------------------------------------------------------------- 设置

def load_settings():
    data = {"auto_update": True, "last_model": "", "failed_update": ""}
    try:
        data.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save_settings(**changes):
    data = load_settings()
    data.update(changes)
    SETTINGS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- 版本和配置

def control_dir():
    """当前启用的 Control 版本目录（升级后会变，每次都重新读）。"""
    active = json.loads((CONTROL_ROOT / "active.json").read_text(encoding="utf-8"))
    return CONTROL_ROOT / active["folder"]


def read_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("model_name") else None


def write_config(path, cfg):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8")
    os.replace(tmp, path)


def config_files(folder):
    return sorted(p for p in folder.glob("strata-*.json") if not p.name.endswith(".shared-settings.json"))


def migrate_configs():
    """把版本目录里的配置复制到 install\\，升级后不会丢。原文件保留（旧的 Start Strata 还在用）。"""
    INSTALL.mkdir(parents=True, exist_ok=True)
    active = control_dir()
    folders = [active] + sorted((d for d in CONTROL_ROOT.iterdir() if d.is_dir() and d != active), reverse=True)
    for folder in folders:
        for src in config_files(folder):
            dst = INSTALL / src.name
            cfg = read_config(src)
            if cfg is None or dst.exists():
                continue
            cfg["cwd"] = str(active)
            cfg["log"] = str(INSTALL / (src.stem + ".log"))
            write_config(dst, cfg)


def missing_files(cfg):
    paths = list((cfg.get("own_gguf_files") or {}).values())
    args = cfg.get("args") or []
    paths += [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--native", "--ple-gguf")]
    return [p for p in paths if not Path(p).exists()]


def list_models():
    migrate_configs()
    models = []
    for path in config_files(INSTALL):
        cfg = read_config(path)
        if cfg:
            models.append({"name": cfg["model_name"], "label": cfg.get("display_name") or cfg["model_name"],
                           "config": path, "missing": missing_files(cfg)})
    return models


def repair_config(path):
    """启动前修正指向旧版本目录的路径（升级会删掉旧目录）。"""
    cfg = read_config(path)
    active = control_dir()
    changed = False
    cwd = Path(cfg.get("cwd") or "")
    if cwd.parent == CONTROL_ROOT and cwd != active or not cwd.is_dir():
        cfg["cwd"], changed = str(active), True
    vision = cfg.get("vision")
    if isinstance(vision, dict) and vision.get("exe") and not Path(vision["exe"]).exists():
        exe = Path(vision["exe"])
        root = exe.parent.parent                       # ...\engine
        found = sorted((p for p in root.glob(f"*/{exe.name}")), key=lambda p: p.stat().st_mtime)
        if found:
            vision["exe"], changed = str(found[-1]), True
    if changed:
        write_config(path, cfg)


# ---------------------------------------------------------------- 进程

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


# ---------------------------------------------------------------- 升级

def _strata(*args, **kw):
    control = control_dir()
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return subprocess.run([str(control / "python" / "python.exe"), str(control / "strata.py"), *args],
                          cwd=control, env=env, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, **kw)


def check_update():
    """返回可升级项列表，例如 ['engine 0.1.81→0.1.94', ...]；空列表表示已是最新。"""
    r = _strata("update", "--check", "--json", capture_output=True, text=True, encoding="utf-8", timeout=120)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        raise LauncherError("检查更新失败: " + (r.stderr or r.stdout).strip()[-300:])
    if not data.get("ok"):
        raise LauncherError("检查更新失败: " + r.stdout[:300])
    items = []
    engine = data.get("engine") or {}
    if engine.get("status") == "available":
        items.append(f"engine {engine['installed']['version']}→{engine['offered']['version']}")
    for shape in data.get("shape_engines") or []:
        if shape.get("status") == "available":
            items.append(f"{shape['shape']} {shape['installed']}→{shape['offered']}")
    control = data.get("control") or {}
    if control.get("status") == "available":
        items.append(f"control {control['installed']}→{control['offered']}")
    return items


def backup_configs():
    target = BACKUP_DIR / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for folder in [INSTALL] + [d for d in CONTROL_ROOT.iterdir() if d.is_dir()]:
        for path in config_files(folder):
            dst = target / folder.name / path.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dst)
    shutil.copy2(CONTROL_ROOT / "active.json", target / "active.json")
    return target


def upgrade():
    """用 Strata 自带的 update（验签名 + 试启动 + 失败回退）。要求当前没有模型在跑。"""
    with lock:
        if find_servers():
            raise LauncherError("有模型正在运行，先停止再升级")
        items = check_update()
        if not items:
            return []
        migrate_configs()
        backup_configs()
        done = items
        # 旧 Control 升级自己之后，新 Control 可能还认得更多可升级项，所以最多跑两遍
        for _ in range(2):
            with open(UPDATE_LOG, "a", encoding="utf-8") as out:
                out.write(f"\n===== {datetime.datetime.now():%F %T} {items} =====\n")
                out.flush()
                r = _strata("update", "--yes", stdout=out, stderr=subprocess.STDOUT, timeout=3600)
            left = check_update()
            if r.returncode != 0 or not left:
                break
            items = left
        migrate_configs()
        for model in list_models():
            repair_config(model["config"])
        if r.returncode != 0 or left:
            raise LauncherError(f"升级没完全成功 (exit {r.returncode})，剩余: {left}\n看 {UPDATE_LOG}")
        return done


# ---------------------------------------------------------------- 命令行

def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = argv[0] if argv else "status"
    if cmd == "list":
        for m in list_models():
            print(m["name"], "|", m["label"], "| 缺文件" if m["missing"] else "| ok")
    elif cmd == "start":
        hits = [m for m in list_models() if argv[1].lower() in (m["name"] + " " + m["label"]).lower()]
        if len(hits) != 1:
            raise LauncherError(f"匹配到 {len(hits)} 个模型: {[m['name'] for m in hits]}")
        t0 = time.time()
        proc, url = start_server(hits[0]["name"])
        wait_ready(proc, url)
        print(f"ready {url} pid={proc.pid} {time.time() - t0:.0f}s")
    elif cmd == "stop":
        print("stopped", stop_server())
    elif cmd == "status":
        servers = find_servers()
        for s in servers:
            print(s["proc"].pid, s["model"], s["url"], "ready" if is_ready(s["url"]) else "loading")
        if not servers:
            print("not running")
    elif cmd == "check":
        print(check_update() or "已是最新")
    elif cmd == "upgrade":
        print(upgrade() or "已是最新")
    else:
        raise LauncherError(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except LauncherError as e:
        print("错误:", e)
        sys.exit(1)
