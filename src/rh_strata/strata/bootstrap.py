"""全新机器：把随程序打包的 Strata Control 解压到位。引擎由 Strata 在添加模型时按显卡自动下载。"""
import hashlib
import json
import os
import shutil
import zipfile

from rh_strata.errors import LauncherError
from rh_strata.paths import CONTROL_ROOT, VENDOR
from rh_strata.strata.control import is_installed


def _long(path):
    """突破 Windows 260 字符路径限制。"""
    return "\\\\?\\" + os.path.abspath(path)


def ensure_control(log):
    """已经装过就什么都不做（绝不覆盖或降级现有安装）。返回是否新装了。"""
    if is_installed():
        return False
    try:
        lock = json.loads((VENDOR / "strata.lock.json").read_text(encoding="utf-8"))
        archive = VENDOR / "strata-control.zip"
        log(f"校验内置的 Strata {lock['version']}…")
        with open(archive, "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
    except OSError as e:
        raise LauncherError(f"程序里缺少 Strata 安装包，请重新下载本程序 ({e})")
    if digest != lock["sha256"]:
        raise LauncherError("内置的 Strata 安装包损坏，请重新下载本程序")

    CONTROL_ROOT.mkdir(parents=True, exist_ok=True)
    stage, final = CONTROL_ROOT / ".unpack", CONTROL_ROOT / lock["version"]
    shutil.rmtree(_long(stage), ignore_errors=True)          # 上次中断留下的
    log("解压运行环境（首次运行，约一分钟）…")
    with zipfile.ZipFile(archive) as z:
        z.extractall(_long(stage))
    shutil.rmtree(_long(final), ignore_errors=True)
    os.replace(_long(stage), _long(final))
    # 最后才写指针：中途被打断的话，下次启动会重来
    pointer = CONTROL_ROOT / "active.json"
    temp = pointer.with_suffix(".tmp")
    temp.write_text(json.dumps({"version": lock["version"], "folder": lock["version"], "sha256": lock["sha256"]}),
                    encoding="utf-8")
    os.replace(temp, pointer)
    if not is_installed():
        raise LauncherError("解压后仍缺少文件，可能被杀毒软件拦截了")
    log("运行环境就绪")
    return True
