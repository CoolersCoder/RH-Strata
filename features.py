"""面向程序员的功能：参数、调优、接入编程工具、测速、监控。"""
import json
import subprocess
import time
import urllib.request
import uuid

import strata_core as core

HARNESSES = ["claude-code", "codex", "opencode", "cline", "pi", "omp", "hermes", "openclaw"]
BENCH_FILE = core.LAUNCHER / "bench.json"


def http(url, path, body=None, timeout=5):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url + path, data, {"Content-Type": "application/json"} if body is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def gpu():
    r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
                        "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                       creationflags=core.NO_WINDOW)
    name, used, total, util, temp, power = [x.strip() for x in r.stdout.splitlines()[0].split(",")]
    num = lambda s: float(s) if s.replace(".", "", 1).isdigit() else 0
    return {"name": name, "used": num(used), "total": num(total), "util": num(util), "temp": num(temp), "power": num(power)}


def model_info(model):
    cfg = core.read_config(model["config"]) or {}
    args = cfg.get("args") or []
    user = cfg.get("user_args") or []

    def arg(flag):
        for source in (user, args):
            if flag in source[:-1]:
                return source[source.index(flag) + 1]

    ctx = arg("--max-context")
    return {"name": model["name"], "label": model["label"], "missing": model["missing"],
            "family": cfg.get("arch", ""), "context": f"{int(ctx) // 1024}K" if ctx else "-",
            "vision": "--vision" in args or bool(cfg.get("vision")), "effort": cfg.get("effort") or "-",
            "custom": bool(cfg.get("custom"))}


def config_path(name):
    model = next((m for m in core.list_models() if m["name"] == name), None)
    if not model:
        raise core.LauncherError(f"没有这个模型: {name}")
    return model["config"]


def config_tool(name, action, payload=None):
    control = core.control_dir()
    # -P：不把脚本所在目录放进 sys.path（打包后那里全是别的 Python 版本的 DLL）
    cmd = [str(control / "python" / "python.exe"), "-P", str(core.RES / "cfgtool.py"), str(config_path(name)), action]
    if payload is not None:
        cmd.append(json.dumps(payload))
    r = subprocess.run(cmd, cwd=control, capture_output=True, text=True, encoding="utf-8", timeout=60,
                       creationflags=core.NO_WINDOW)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise core.LauncherError((r.stderr or r.stdout).strip()[-400:])
    if not out["ok"]:
        raise core.LauncherError(out["error"])
    return out["data"]


def cli(*args, timeout=180):
    """跑一个 strata 子命令，返回全部输出。"""
    r = core._strata(*args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    text = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
    return r.returncode, text


def script_stream(script, args, on_line, on_proc):
    """用 Strata 的 Python 跑长任务：逐行回调输出，on_proc 拿到进程用于取消。"""
    control = core.control_dir()
    # STRATA_CONTROL_INSTALL：和桌面版一样告诉 setup.py 依赖是自带的（这个 Python 没有 pip）
    env = dict(core.os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", STRATA_CONTROL_INSTALL="1")
    proc = subprocess.Popen([str(control / "python" / "python.exe"), str(control / script), *args], cwd=control,
                            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", creationflags=core.NO_WINDOW)
    on_proc(proc)
    for line in proc.stdout:
        on_line(line.rstrip())
    return proc.wait()


def connect_args(harness, server):
    if harness not in HARNESSES:
        raise core.LauncherError("不支持的工具")
    ctx = str(server.get("ctx") or 32768)
    return ["connect", harness, "--url", server["url"], "--model", server["model"], "--context", ctx]


def snippets(url, model):
    return {
        "OpenAI base_url": f"{url}/v1",
        "Anthropic base_url": url,
        "model": model,
        "curl": f'curl {url}/v1/chat/completions -H "Content-Type: application/json" '
                f'-d "{{\\"model\\":\\"{model}\\",\\"messages\\":[{{\\"role\\":\\"user\\",\\"content\\":\\"hi\\"}}]}}"',
        "Python": f'from openai import OpenAI\nclient = OpenAI(base_url="{url}/v1", api_key="strata-local")\n'
                  f'r = client.chat.completions.create(model="{model}",\n'
                  f'    messages=[{{"role": "user", "content": "hi"}}])\nprint(r.choices[0].message.content)',
    }


BENCH_CASES = [
    ("短问答", "Explain what a mutex is in two sentences.", 200),
    ("写代码", "Write a Python LRU cache class with type hints and a short usage example.", 600),
    ("长提示词", "Summarize the following log in three bullet points.\n" +
     "".join(f"[{i:05d}] worker-{i % 7} processed batch {i * 37 % 1009} in {i % 89} ms status=ok\n" for i in range(300)), 200),
]


def bench(url, model, label, log):
    """三个固定场景，读服务端返回的 timings。开头加随机串避免命中缓存。"""
    cases = []
    for name, prompt, max_tokens in BENCH_CASES:
        log(f"运行: {name} …")
        body = {"model": model, "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": f"(run {uuid.uuid4().hex})\n{prompt}"}]}
        t0 = time.time()
        r = http(url, "/v1/chat/completions", body, timeout=600)
        t = r.get("timings") or {}
        case = {"name": name, "prompt_tokens": t.get("prompt_n"), "output_tokens": t.get("predicted_n"),
                "read_tok_s": round(t.get("prompt_per_second") or 0), "gen_tok_s": round(t.get("predicted_per_second") or 0, 1),
                "first_ms": round(t.get("prompt_ms") or 0), "seconds": round(time.time() - t0, 1)}
        cases.append(case)
        log(f"  生成 {case['gen_tok_s']} tok/s · 读取 {case['read_tok_s']} tok/s · 首字 {case['first_ms']} ms")
    runs = bench_history()
    runs.insert(0, {"time": time.strftime("%m-%d %H:%M"), "model": label, "cases": cases,
                    "engine": engine_version()})
    BENCH_FILE.write_text(json.dumps(runs[:50], ensure_ascii=False), encoding="utf-8")


def bench_history():
    try:
        return json.loads(BENCH_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def engine_version():
    try:
        state = json.loads((core.COMPONENTS / ".updates" / "state.json").read_text(encoding="utf-8-sig"))
        return state["engine"]["active"].split("-")[0]
    except (OSError, ValueError, KeyError):
        return "?"


def read_log(offset):
    """从 offset 起增量读日志；offset<0 或日志轮换过则读末尾。"""
    try:
        size = core.LOG.stat().st_size
        with open(core.LOG, "rb") as f:
            if offset < 0 or offset > size:
                offset = max(0, size - 60000)
            f.seek(offset)
            data = f.read(200000)
    except OSError:
        return {"offset": 0, "text": "", "reset": True}
    cut = data.rfind(b"\n") + 1
    return {"offset": offset + cut, "text": data[:cut].decode("utf-8", "replace")}


# ---------------------------------------------------------------- 模型目录

SCAN_LOG = core.LAUNCHER / "model-scan.log"
_logged = set()


def scan_log(line):
    """界面上不显示的模型都记在这里，方便以后判断是程序问题还是模型问题。同一行每次运行只记一次。"""
    if line not in _logged:
        _logged.add(line)
        with open(SCAN_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%F %T')} {line}\n")


def usable_models():
    """只返回文件齐全的模型。"""
    out = []
    for m in core.list_models():
        if m["missing"]:
            scan_log(f"隐藏(缺文件) {m['name']} 配置={m['config']} 缺={m['missing']}")
        else:
            out.append(model_info(m))
    return out


def model_dirs():
    """用户配的扫描目录；还没配过就从现有模型推出来。"""
    saved = core.load_settings().get("model_dirs")
    if saved is not None:
        return saved
    found = [(core.read_config(m["config"]) or {}).get("own_gguf_dir") for m in core.list_models()]
    found.append(str(core.HOME / "Models"))
    return sorted({d for d in found if d and core.os.path.isdir(d)})


def _norm(path):
    return core.os.path.normcase(core.os.path.abspath(path))


def used_files():
    """现有运行配置用到的模型文件。"""
    used = set()
    for m in core.list_models():
        cfg = core.read_config(m["config"]) or {}
        args = cfg.get("args") or []
        paths = list((cfg.get("own_gguf_files") or {}).values())
        paths += [args[i + 1] for i, a in enumerate(args[:-1]) if a == "--native"]
        used.update(_norm(p) for p in paths)
    return used


def main_file(files):
    """认一个模型靠它的第一个权重文件（第二个分片和视觉文件常被几个模型共用）。"""
    return next((f for f in files if f["role"] in ("shard1", "model")), files[0])


def scan(folder):
    r = core._strata("scan", folder, "--output", "json", capture_output=True, text=True, encoding="utf-8",
                     errors="replace", timeout=300)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        scan_log(f"扫描失败 目录={folder} exit={r.returncode} 输出={(r.stderr or r.stdout).strip()[-1000:]}")
        raise core.LauncherError("扫描失败: " + (r.stderr or r.stdout).strip()[-300:])
    used = used_files()
    builds, claimed = [], set()
    for b in data.get("builds") or []:
        files = b.get("files") or []
        if not files:
            continue
        claimed.update(_norm(f["path"]) for f in files)
        if not b["can_start"]:
            scan_log(f"隐藏(不能启动) {b['title']} 目录={folder} state={b.get('state')} 缺={json.dumps(b.get('missing'), ensure_ascii=False)}")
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
    stem = first["name"].rsplit(".", 1)[0]
    label = "".join(c if c.isalnum() or c in "-._" else "-" for c in stem.split("-00001-of-")[0])[:60]
    args = ["--setup", "--no-start", "--yes", "--family", build["family"], "--model", build["model"],
            "--gguf-dir", core.os.path.dirname(first["path"])]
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
    if not any(m["name"] == name for m in core.list_models()):
        raise core.LauncherError(f"没有这个模型: {name}")
    if any(s["model"] == name for s in core.find_servers()):
        raise core.LauncherError("这个模型正在运行，先停止")
    core.backup_configs()
    for folder in [core.INSTALL] + [d for d in core.CONTROL_ROOT.iterdir() if d.is_dir()]:
        for path in core.config_files(folder):
            if (core.read_config(path) or {}).get("model_name") == name:
                path.unlink()
                (folder / f"run-{name}.bat").unlink(missing_ok=True)
