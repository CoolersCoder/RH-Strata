"""测速。"""
import json
import time
import uuid

from rh_strata.paths import BENCH_FILE
from rh_strata.strata.server import http
from rh_strata.strata.updates import engine_version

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
