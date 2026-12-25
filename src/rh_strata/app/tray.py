"""托盘图标和菜单。"""
import pystray
from PIL import Image, ImageDraw

COLORS = {"stopped": "#8b98ad", "loading": "#f2b01e", "running": "#22c55e", "failed": "#ef4444", "busy": "#3987e5"}

TEXT = {"stopped": "已停止", "loading": "加载中", "running": "运行中", "failed": "启动失败", "busy": "处理中"}

def make_icon(color):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=16, fill="#0f172a")
    for i, w in enumerate((40, 30, 36)):        # 三层 = strata
        y = 15 + i * 13
        d.rounded_rectangle((12, y, 12 + w, y + 8), radius=4, fill=color)
    return img


def create(ctl, show, quit_app):
    def guard(fn):
        def act(*_):
            try:
                fn()
            except Exception as e:
                ctl.toast(str(e), "error")
        return act

    def menu():
        yield pystray.MenuItem("打开控制台", show, default=True)
        yield pystray.MenuItem(TEXT[ctl.state] + (f" · {ctl.server['label']}" if ctl.server else ""), None, enabled=False)
        yield pystray.Menu.SEPARATOR
        for m in ctl.models:
            yield pystray.MenuItem(m["label"], guard(lambda n=m["name"]: ctl.start(n)), radio=True,
                                   checked=lambda _, n=m["name"]: bool(ctl.server) and ctl.server["model"] == n,
                                   enabled=not m["missing"])
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem("停止模型", guard(ctl.stop))
        yield pystray.MenuItem("退出（模型继续运行）", quit_app)

    return pystray.Icon("strata", make_icon(COLORS["stopped"]), "Strata", pystray.Menu(menu))
