# RH-Strata

Strata（本地 LLM 运行器）的 Windows 控制台。pywebview 窗口 + pystray 托盘，PyInstaller 打成单个 exe。

## 文件

- `strata_core.py` — 路径、模型配置、启停进程、升级。可当命令行用：`list|start|stop|status|check|upgrade`
- `features.py` — 参数、测速、接入工具、日志、GPU
- `cfgtool.py` — 用 **Strata 自带的 Python** 运行，复用它的配置校验
- `strata_app.pyw` — 控制器、托盘、窗口、给页面调用的 `Api`
- `ui/` — 无框架的 HTML/CSS/JS
- `build.ps1` — 打包

## 踩过的坑，改代码时注意

- `ui/app.js` 里**不要定义名为 `chrome` 的全局**：会覆盖 `window.chrome`，pywebview 桥接整个失效。
- 页面用 `file://` 加载。走 pywebview 的本地 HTTP 服务会被 AdGuard 之类的过滤器注入和打断。
- 不要加禁止 `eval` 的 CSP：pywebview 靠它注入桥接。
- 打包后启动时要 `SetDllDirectoryW(None)`，并用 `python -P` 运行 `cfgtool.py`，否则 Strata 的进程会加载到本程序打包的 DLL。
- Control 版本目录每次升级都会变：读 `components\control\active.json`，不要写死版本号。旧版本目录会被删。
- 模型配置以 `%LOCALAPPDATA%\Strata\install\` 为准。
- 服务没有 API key：只能绑 Tailscale IP 或 `127.0.0.1`，绝不绑 `0.0.0.0`。
- 日志和模型输出只能用 `textContent` 渲染，页面能调用本机函数。
- 调用 `setup.py` 要带 `STRATA_CONTROL_INSTALL=1`（Strata 的 Python 没有 pip）；`--custom-label` 只有部分模型系列接受（`features.LABEL_FAMILIES`）。
- 界面只显示文件齐全、能识别的模型；被隐藏的记在 `Documents\Strata\launcher\model-scan.log`，先看日志判断是程序问题还是模型问题。
- 调优页暂时不维护（用户决定以后做），不要删。

## 验证

不写单元测试，做功能测试：设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333` 后启动 exe，用 Playwright `connect_over_cdp` 操作真实窗口并截图。CSP 不影响 `page.evaluate`，但 `wait_for_function` 传字符串会走 `eval`。
测试会启停模型，先确认显卡没在被别人用。`connect` 只测预览和 `--check`，不要对真实配置做 `--write`。
