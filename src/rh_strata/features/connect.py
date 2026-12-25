"""接入编程工具。"""
from rh_strata.errors import LauncherError

HARNESSES = ["claude-code", "codex", "opencode", "cline", "pi", "omp", "hermes", "openclaw"]


def connect_args(harness, server):
    if harness not in HARNESSES:
        raise LauncherError("不支持的工具")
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
