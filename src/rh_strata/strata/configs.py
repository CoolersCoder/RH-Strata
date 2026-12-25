"""模型运行配置 (strata-*.json)。%LOCALAPPDATA%\\Strata\\install 里的为准。"""
import datetime
import json
import os
import shutil
from pathlib import Path

from rh_strata.errors import LauncherError
from rh_strata.paths import BACKUP_DIR, CONTROL_ROOT, INSTALL
from rh_strata.strata.control import control_dir, is_installed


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
    if not is_installed():
        return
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
    paths += [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--native", "--model", "--ple-gguf")]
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


def backup_configs():
    target = BACKUP_DIR / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for folder in [INSTALL] + [d for d in CONTROL_ROOT.iterdir() if d.is_dir()]:
        for path in config_files(folder):
            dst = target / folder.name / path.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dst)
    shutil.copy2(CONTROL_ROOT / "active.json", target / "active.json")
    return target


def config_path(name):
    model = next((m for m in list_models() if m["name"] == name), None)
    if not model:
        raise LauncherError(f"没有这个模型: {name}")
    return model["config"]
