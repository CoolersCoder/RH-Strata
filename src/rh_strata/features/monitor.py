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
