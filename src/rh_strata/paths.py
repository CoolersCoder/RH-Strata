"""所有磁盘位置和固定常量。"""
import json
import os
import subprocess
import sys
from pathlib import Path

APPDATA = Path(os.environ["LOCALAPPDATA"]) / "Strata"
ROAMING_SETTINGS = Path(os.environ["APPDATA"]) / "Strata" / "settings.json"    # Strata 自己的设置
COMPONENTS = APPDATA / "components"
CONTROL_ROOT = COMPONENTS / "control"
INSTALL = APPDATA / "install"          # 稳定目录：任何版本的 Strata 都会读这里的配置
FROZEN = getattr(sys, "frozen", False)
RESOURCES = (Path(sys._MEIPASS) / "rh_strata" if FROZEN else Path(__file__).resolve().parent) / "resources"
VENDOR = Path(sys._MEIPASS) / "vendor" if FROZEN else Path(__file__).resolve().parents[2] / "build" / "vendor"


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
SCAN_LOG = LAUNCHER / "model-scan.log"
BENCH_FILE = LAUNCHER / "bench.json"
