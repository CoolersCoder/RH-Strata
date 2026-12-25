"""读写模型运行配置。用 Strata 自带的 Python 运行（cwd = 当前 Control 目录），复用官方的校验规则。

python cfgtool.py <config> view | restore | set <json>
"""
import json
import shutil
import sys
from pathlib import Path

sys.path[:0] = [".", "serve"]
import runconfig                      # noqa: E402  官方网页设置用的同一套校验和备份
from strata_control import user_args  # noqa: E402

# 引擎参数和配置键：官方清单之外、写代码时常调的几项。只有配置里本来就有的才显示。
EXTRA = [
    ("context", "arg", "--max-context", ["32768", "65536", "131072", "262144"], "上下文长度（越大越占内存/显存）"),
    ("kv", "arg", "--kv", ["int8", "q4_0"], "KV cache 精度：q4_0 更省显存，int8 更准"),
    ("effort", "key", "effort", ["off", "low", "high", "xhigh"], "默认思考强度（请求里自己指定时以请求为准）"),
    ("thinking", "key", "thinking", ["on", "off"], "默认是否思考"),
]


def current_args(cfg):
    return user_args.merge(list(cfg.get("args") or []), user_args.capture(cfg))


def extra_value(cfg, kind, name):
    if kind == "key":
        return cfg.get(name)
    args = current_args(cfg)
    return args[args.index(name) + 1] if name in args[:-1] else None


def view(cfg, path):
    fields = []
    for key, kind, name, choices, help_ in EXTRA:
        value = extra_value(cfg, kind, name)
        if value is None:
            continue
        if str(value) not in choices:
            choices = [str(value)] + choices
        fields.append({"key": key, "value": str(value), "kind": "enum", "choices": choices, "help": help_, "common": True})
    for f in runconfig.view(cfg, path)["keys"]:
        f["common"] = f["key"] in ("vram_reserve_mib", "idle_unload_s", "sampling.temperature", "reasoning_budget_tokens")
        fields.append(f)
    return fields


def apply(cfg, changes):
    extra = {e[0]: e for e in EXTRA}
    official = {k: v for k, v in changes.items() if k not in extra}
    if official:
        cfg, _ = runconfig.apply(cfg, official)
    for key, value in changes.items():
        if key not in extra:
            continue
        _, kind, name, choices, _help = extra[key]
        if str(value) not in choices:
            raise ValueError(f"{key}: 只能是 {', '.join(choices)}")
        if kind == "key":
            cfg[name] = value
            continue
        mine = user_args.set_flag(user_args.capture(cfg), name, value)
        cfg["args"] = user_args.merge(cfg.get("args"), [name, str(value)])
        user_args.stamp(cfg, mine)
    return cfg


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    path, action = Path(sys.argv[1]), sys.argv[2]
    bak = path.with_name(path.name + ".bak")
    try:
        if action == "view":
            result = view(runconfig.load(path), path)
        elif action == "restore":
            if not bak.exists():
                raise ValueError("没有可恢复的上一份配置")
            shutil.copyfile(bak, path)
            result = True
        else:
            runconfig.save(path, apply(runconfig.load(path), json.loads(sys.argv[3])))
            result = True
        print(json.dumps({"ok": True, "data": result}, ensure_ascii=False))
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))


main()
