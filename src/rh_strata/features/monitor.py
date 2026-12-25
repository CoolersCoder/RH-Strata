"""显卡状态和服务日志。"""
import subprocess

from rh_strata.paths import LOG, NO_WINDOW


def gpu():
    r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
                        "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                       creationflags=NO_WINDOW)
    name, used, total, util, temp, power = [x.strip() for x in r.stdout.splitlines()[0].split(",")]

    def num(s):
        return float(s) if s.replace(".", "", 1).isdigit() else 0

    return {"name": name, "used": num(used), "total": num(total), "util": num(util), "temp": num(temp), "power": num(power)}


MIN_DRIVER = (580, 65)      # Strata CUDA 13 引擎的最低驱动


def environment_warning():
    """装不了的东西（显卡、驱动）提前说清楚。没问题返回空串。"""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"], capture_output=True,
                           text=True, timeout=10, creationflags=NO_WINDOW)
        version = r.stdout.split()[0]
        parts = tuple(int(x) for x in version.split(".")[:2])
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return "没有检测到 NVIDIA 显卡驱动。请先安装显卡驱动 (nvidia.com/drivers)，否则模型跑不起来。"
    if parts < MIN_DRIVER:
        return f"NVIDIA 驱动 {version} 太旧，需要 580.65 或更新 (nvidia.com/drivers)。"
    return ""


def read_log(offset):
    """从 offset 起增量读日志；offset<0 或日志轮换过则读末尾。"""
    try:
        size = LOG.stat().st_size
        with open(LOG, "rb") as f:
            if offset < 0 or offset > size:
                offset = max(0, size - 60000)
            f.seek(offset)
            data = f.read(200000)
    except OSError:
        return {"offset": 0, "text": "", "reset": True}
    cut = data.rfind(b"\n") + 1
    return {"offset": offset + cut, "text": data[:cut].decode("utf-8", "replace")}
