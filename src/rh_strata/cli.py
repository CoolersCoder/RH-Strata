"""命令行: python -m rh_strata.cli list | start <名称片段> | stop | status | check | upgrade"""
import sys
import time

from rh_strata.errors import LauncherError
from rh_strata.strata.configs import list_models
from rh_strata.strata.server import find_servers, is_ready, start_server, stop_server, wait_ready
from rh_strata.strata.updates import check_update, upgrade


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = argv[0] if argv else "status"
    if cmd == "list":
        for m in list_models():
            print(m["name"], "|", m["label"], "| 缺文件" if m["missing"] else "| ok")
    elif cmd == "start":
        hits = [m for m in list_models() if argv[1].lower() in (m["name"] + " " + m["label"]).lower()]
        if len(hits) != 1:
            raise LauncherError(f"匹配到 {len(hits)} 个模型: {[m['name'] for m in hits]}")
        t0 = time.time()
        proc, url = start_server(hits[0]["name"])
        wait_ready(proc, url)
        print(f"ready {url} pid={proc.pid} {time.time() - t0:.0f}s")
    elif cmd == "stop":
        print("stopped", stop_server())
    elif cmd == "status":
        servers = find_servers()
        for s in servers:
            print(s["proc"].pid, s["model"], s["url"], "ready" if is_ready(s["url"]) else "loading")
        if not servers:
            print("not running")
    elif cmd == "check":
        print(check_update() or "已是最新")
    elif cmd == "upgrade":
        print(upgrade() or "已是最新")
    else:
        raise LauncherError(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except LauncherError as e:
        print("错误:", e)
        sys.exit(1)
