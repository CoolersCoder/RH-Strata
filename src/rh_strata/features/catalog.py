"""模型清单：扫描目录、添加、移除。"""
import json
import os
import time

from rh_strata.errors import LauncherError
from rh_strata.paths import CONTROL_ROOT, HOME, INSTALL, SCAN_LOG
from rh_strata.settings import load_settings
from rh_strata.strata import server
from rh_strata.strata.configs import backup_configs, config_files, list_models, read_config
from rh_strata.strata.control import run

_logged = set()


def scan_log(line):
    """界面上不显示的模型都记在这里，方便以后判断是程序问题还是模型问题。同一行每次运行只记一次。"""
    if line not in _logged:
        _logged.add(line)
        with open(SCAN_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%F %T')} {line}\n")


def model_info(model):
    cfg = read_config(model["config"]) or {}
    args = cfg.get("args") or []
    user = cfg.get("user_args") or []

    def arg(flag):
        for source in (user, args):
            if flag in source[:-1]:
                return source[source.index(flag) + 1]

    ctx = arg("--max-context") or arg("--ctx")
    return {"name": model["name"], "label": model["label"], "missing": model["missing"],
            "family": cfg.get("arch", ""), "context": f"{int(ctx) // 1024}K" if ctx else "-",
            "vision": "--vision" in args or bool(cfg.get("vision")), "effort": cfg.get("effort") or "-",
            "custom": bool(cfg.get("custom"))}


def usable_models():
    """只返回文件齐全的模型。"""
    out = []
    for m in list_models():
        if m["missing"]:
            scan_log(f"隐藏(缺文件) {m['name']} 配置={m['config']} 缺={m['missing']}")
        else:
            out.append(model_info(m))
    return out


def model_dirs():
    """用户配的扫描目录；还没配过就从现有模型推出来。"""
    saved = load_settings().get("model_dirs")
    if saved is not None:
        return saved
    found = [(read_config(m["config"]) or {}).get("own_gguf_dir") for m in list_models()]
    found.append(str(HOME / "Models"))
    return sorted({d for d in found if d and os.path.isdir(d)})


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def used_files():
    """现有运行配置用到的模型文件。"""
    used = set()
    for m in list_models():
        cfg = read_config(m["config"]) or {}
        args = cfg.get("args") or []
        paths = list((cfg.get("own_gguf_files") or {}).values())
        paths += [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--native", "--model")]
        used.update(_norm(p) for p in paths)
    return used


def main_file(files):
    """认一个模型靠它的第一个权重文件（第二个分片和视觉文件常被几个模型共用）。"""
    return next((f for f in files if f["role"] in ("shard1", "model")), files[0])


# strata scan 认不出第三方的 NemoChonk GSQ-RCO 文件，但 setup.py 按这个文件名规则接受它（strata_control/nemochonk_family.py）
NEMOCHONK_QUANTS = ("IQ3_S", "IQ3_XXS", "IQ2_S", "IQ2_XS", "IQ2_XXS")


def nemochonk_gguf(file):
    name = file["name"]
    lower = name.lower()
    if file.get("arch") != "nemochonk" or not (lower.startswith("nemochonk") and "gsq-rco" in lower and lower.endswith(".gguf")):
        return None
    quant = next((q for q in NEMOCHONK_QUANTS if lower.endswith(f"-{q.lower()}.gguf")), None)
    if not quant:
        return None
    return {"family": "nemochonk", "model": f"GSQ-RCO-{quant}", "title": name[:-5], "canStart": True, "singleFile": True,
            "files": [{"role": "model", "path": file["path"], "name": name}], "size": round(file["bytes"] / 1e9, 1),
            "missing": [], "downloadGb": 0, "added": False}


def scan(folder):
    r = run("scan", folder, "--output", "json", capture_output=True, text=True, encoding="utf-8",
                     errors="replace", timeout=300)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        scan_log(f"扫描失败 目录={folder} exit={r.returncode} 输出={(r.stderr or r.stdout).strip()[-1000:]}")
        raise LauncherError("扫描失败: " + (r.stderr or r.stdout).strip()[-300:])
    used = used_files()
    builds, claimed = [], set()
    for b in data.get("builds") or []:
        files = b.get("files") or []
        if not files:
            continue
        claimed.update(_norm(f["path"]) for f in files)
        if not b["can_start"]:
            missing = json.dumps(b.get("missing"), ensure_ascii=False)
            scan_log(f"隐藏(不能启动) {b['title']} 目录={folder} state={b.get('state')} 缺={missing}")
            continue
        builds.append({"family": b["family"], "model": b["model"], "title": b["title"], "canStart": b["can_start"],
                       "files": [{"role": f["role"], "path": f["path"], "name": f["name"]} for f in files],
                       "size": round(sum(f.get("bytes") or 0 for f in files) / 1e9, 1),
                       "missing": [x.get("role", "?") if isinstance(x, dict) else str(x)
                                   for x in (b.get("missing") or []) + (b.get("optional_missing") or [])],
                       "downloadGb": b.get("download_gb") or 0,
                       "added": _norm(main_file(files)["path"]) in used})
    for f in data.get("files") or []:
        if f.get("role") == "model" and _norm(f["path"]) not in claimed:
            build = nemochonk_gguf(f)
            if build:
                build["added"] = _norm(f["path"]) in used
                builds.append(build)
                continue
            scan_log(f"认不出 {f['path']} {f['bytes'] / 1e9:.1f}GB arch={f.get('arch')} quant={f.get('quant')} "
                     f"family={f.get('family')} verified={f.get('verified')} note={f.get('note')!r}")
    for problem in data.get("problems") or []:
        scan_log(f"扫描问题 目录={folder} {json.dumps(problem, ensure_ascii=False)}")
    return {"dir": folder, "builds": builds}


# setup.py 接受 --custom-label 的模型系列（其它系列传了会直接报错）
LABEL_FAMILIES = {"coder", "gyro", "hy4-flash", "inkling-2-mini", "ling-3.2-air", "nemochonk", "ornith", "qwen",
                  "qwen36", "qwen4-35b-a3b", "swift", "unsloth"}


def add_args(folder, build):
    """setup.py 的参数：只生成运行配置 (--no-start)，不启动。能给自定义名字就给，免得覆盖现有配置。"""
    first = main_file(build["files"])
    if build.get("singleFile"):     # 实测通过的用法：--gguf-dir 直接给文件，32K 上下文
        return ["--setup", "--no-start", "--yes", "--family", build["family"], "--model", build["model"],
                "--gguf-dir", first["path"], "--context", "32768"]
    stem = first["name"].rsplit(".", 1)[0]
    label = "".join(c if c.isalnum() or c in "-._" else "-" for c in stem.split("-00001-of-")[0])[:60]
    args = ["--setup", "--no-start", "--yes", "--family", build["family"], "--model", build["model"],
            "--gguf-dir", os.path.dirname(first["path"])]
    if build["family"] in LABEL_FAMILIES:
        args += ["--custom-label", label]
    if build["family"].startswith("qwen4"):
        for f in build["files"]:
            args += ["--gguf-file", f"{f['role']}={f['path']}"]
    if any(m in ("vision", "mmproj") for m in build["missing"]):
        args += ["--vision", "no"]
    return args


def remove_model(name):
    """从列表里移除模型：只删运行配置（各版本目录里的副本一起删，先备份），模型文件不动。"""
    if not any(m["name"] == name for m in list_models()):
        raise LauncherError(f"没有这个模型: {name}")
    if any(s["model"] == name for s in server.find_servers()):
        raise LauncherError("这个模型正在运行，先停止")
    backup_configs()
    for folder in [INSTALL] + [d for d in CONTROL_ROOT.iterdir() if d.is_dir()]:
        for path in config_files(folder):
            if (read_config(path) or {}).get("model_name") == name:
                path.unlink()
                (folder / f"run-{name}.bat").unlink(missing_ok=True)
