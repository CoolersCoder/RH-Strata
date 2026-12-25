"""下载打包进 exe 的 Strata Control（版本和 SHA-256 固定在 strata.lock.json）。"""
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "build" / "vendor"


def main():
    lock = json.loads((ROOT / "packaging" / "strata.lock.json").read_text(encoding="utf-8"))
    target = VENDOR / "strata-control.zip"
    VENDOR.mkdir(parents=True, exist_ok=True)
    if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != lock["sha256"]:
        print("下载", lock["url"])
        with urllib.request.urlopen(lock["url"], timeout=60) as r, open(target, "wb") as f:
            shutil.copyfileobj(r, f)
        if hashlib.sha256(target.read_bytes()).hexdigest() != lock["sha256"]:
            target.unlink()
            raise SystemExit("SHA-256 不对，已删除")
    shutil.copy2(ROOT / "packaging" / "strata.lock.json", VENDOR / "strata.lock.json")


if __name__ == "__main__":
    main()
