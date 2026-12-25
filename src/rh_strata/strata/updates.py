"""版本检查和升级（走 Strata 自带的签名更新）。"""
import datetime
import json
import subprocess

from rh_strata.errors import LauncherError
from rh_strata.paths import COMPONENTS, UPDATE_LOG
from rh_strata.strata import server
from rh_strata.strata.configs import backup_configs, list_models, migrate_configs, repair_config
from rh_strata.strata.control import run


def check_update():
    """返回可升级项列表，例如 ['engine 0.1.81→0.1.94', ...]；空列表表示已是最新。"""
    r = run("update", "--check", "--json", capture_output=True, text=True, encoding="utf-8", timeout=120)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        raise LauncherError("检查更新失败: " + (r.stderr or r.stdout).strip()[-300:])
    if not data.get("ok"):
        raise LauncherError("检查更新失败: " + r.stdout[:300])
    items = []
    engine = data.get("engine") or {}
    # 新机器可能只有某个模型的专用引擎、没有主引擎：没装过的东西不算“可升级”
    if engine.get("status") == "available" and engine.get("installed"):
        items.append(f"engine {engine['installed']['version']}→{engine['offered']['version']}")
    for shape in data.get("shape_engines") or []:
        if shape.get("status") == "available" and shape.get("installed"):
            items.append(f"{shape['shape']} {shape['installed']}→{shape['offered']}")
    control = data.get("control") or {}
    if control.get("status") == "available":
        items.append(f"control {control['installed']}→{control['offered']}")
    return items


def upgrade():
    """用 Strata 自带的 update（验签名 + 试启动 + 失败回退）。要求当前没有模型在跑。"""
    with server.lock:
        if server.find_servers():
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
                r = run("update", "--yes", stdout=out, stderr=subprocess.STDOUT, timeout=3600)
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


def engine_version():
    """主引擎版本；只装了模型专用引擎时取其中最新的；什么都没装返回 "-"。"""
    try:
        state = json.loads((COMPONENTS / ".updates" / "state.json").read_text(encoding="utf-8-sig"))
        return state["engine"]["active"].split("-")[0]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    folders = [*COMPONENTS.glob("engine/*-*"), *COMPONENTS.glob("shapes/*/engine/*-*")]
    versions = [f.name.split("-")[0] for f in folders]
    return max(versions, key=lambda v: [int(x) for x in v.split(".") if x.isdigit()], default="-")
