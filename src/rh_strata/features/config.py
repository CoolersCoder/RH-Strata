"""参数页：读写运行配置（交给 Strata 自己的校验）。"""
import json
import subprocess

from rh_strata.errors import LauncherError
from rh_strata.paths import NO_WINDOW, RESOURCES
from rh_strata.strata.configs import config_path
from rh_strata.strata.control import control_dir


def config_tool(name, action, payload=None):
    control = control_dir()
    # -P：不把脚本所在目录放进 sys.path（打包后那里全是别的 Python 版本的 DLL）
    cmd = [str(control / "python" / "python.exe"), "-P", str(RESOURCES / "cfgtool.py"), str(config_path(name)), action]
    if payload is not None:
        cmd.append(json.dumps(payload))
    r = subprocess.run(cmd, cwd=control, capture_output=True, text=True, encoding="utf-8", timeout=60,
                       creationflags=NO_WINDOW)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise LauncherError((r.stderr or r.stdout).strip()[-400:])
    if not out["ok"]:
        raise LauncherError(out["error"])
    return out["data"]
