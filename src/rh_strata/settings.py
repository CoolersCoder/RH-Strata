"""本程序自己的设置 (launcher\\settings.json)。"""
import json

from rh_strata.paths import SETTINGS


def load_settings():
    data = {"auto_update": True, "last_model": "", "failed_update": ""}
    try:
        data.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save_settings(**changes):
    data = load_settings()
    data.update(changes)
    SETTINGS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
