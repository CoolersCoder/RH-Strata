"""当前启用的 Strata Control：定位它、用它自带的 Python 跑命令。"""
import json
import os
import subprocess

from rh_strata.paths import CONTROL_ROOT, NO_WINDOW


def control_dir():
    """当前启用的 Control 版本目录（升级后会变，每次都重新读）。"""
    active = json.loads((CONTROL_ROOT / "active.json").read_text(encoding="utf-8"))
    return CONTROL_ROOT / active["folder"]


def is_installed():
    try:
        folder = control_dir()
    except (OSError, ValueError, KeyError):
        return False
    return (folder / "strata.py").is_file() and (folder / "python" / "python.exe").is_file()


def run(*args, **kw):
    control = control_dir()
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    return subprocess.run([str(control / "python" / "python.exe"), str(control / "strata.py"), *args],
                          cwd=control, env=env, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, **kw)


def cli(*args, timeout=180):
    """跑一个 strata 子命令，返回全部输出。"""
    r = run(*args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    text = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
    return r.returncode, text


def script_stream(script, args, on_line, on_proc):
    """用 Strata 的 Python 跑长任务：逐行回调输出，on_proc 拿到进程用于取消。"""
    control = control_dir()
    # STRATA_CONTROL_INSTALL：和桌面版一样告诉 setup.py 依赖是自带的（这个 Python 没有 pip）
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", STRATA_CONTROL_INSTALL="1")
    proc = subprocess.Popen([str(control / "python" / "python.exe"), str(control / script), *args], cwd=control,
                            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    on_proc(proc)
    for line in proc.stdout:
        on_line(line.rstrip())
    return proc.wait()
