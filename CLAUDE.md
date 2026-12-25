# RH-Strata

Strata（本地 LLM 运行器）的 Windows 控制台。pywebview 窗口 + pystray 托盘，PyInstaller 打成单个 exe。

## 结构

- `src/rh_strata/strata/` — 底层：`bootstrap`(首次安装)、`control`、`configs`、`server`、`updates`
- `src/rh_strata/features/` — `catalog`(扫描/添加/移除)、`config`、`connect`、`bench`、`monitor`
- `src/rh_strata/app/` — `main`(入口)、`controller`、`api`、`tray`、`autostart`
- `src/rh_strata/resources/` — `web/`(无框架，经典脚本按页面拆分，`index.html` 里的顺序就是加载顺序)、`cfgtool.py`(由 **Strata 的 Python** 按路径执行，不能 import 本项目)
- `packaging/` — `build.ps1`、`fetch_strata.py`、`strata.lock.json`(内置 Strata 的版本和 SHA-256)
- 依赖方向: app → features → strata → paths/settings/errors

检查: `uv run ruff check src packaging`

## 踩过的坑，改代码时注意

- 前端脚本里**不要定义名为 `chrome` 的全局**：会覆盖 `window.chrome`，pywebview 桥接整个失效。
- 页面用 `file://` 加载。走 pywebview 的本地 HTTP 服务会被 AdGuard 之类的过滤器注入和打断。
- 不要加禁止 `eval` 的 CSP：pywebview 靠它注入桥接。
- 打包后启动时要 `SetDllDirectoryW(None)`，并用 `python -P` 运行 `resources/cfgtool.py`，否则 Strata 的进程会加载到本程序打包的 DLL。
- Control 版本目录每次升级都会变：读 `components\control\active.json`，不要写死版本号。旧版本目录会被删。
- 模型配置以 `%LOCALAPPDATA%\Strata\install\` 为准。
- 服务没有 API key：只能绑 Tailscale IP 或 `127.0.0.1`，绝不绑 `0.0.0.0`。
- 日志和模型输出只能用 `textContent` 渲染，页面能调用本机函数。
- 调用 `setup.py` 要带 `STRATA_CONTROL_INSTALL=1`（Strata 的 Python 没有 pip）；`--custom-label` 只有部分模型系列接受（`catalog.LABEL_FAMILIES`）。
- 界面只显示文件齐全、能识别的模型；被隐藏的记在 `Documents\Strata\launcher\model-scan.log`，先看日志判断是程序问题还是模型问题。
- 调优页暂时不维护（用户决定以后做），不要删。

- 首次安装只在没有可用 Control 时进行，绝不覆盖现有安装。没有任何模型时不做自动更新（否则白下引擎）。
- NemoChonk 的第三方 GSQ-RCO 文件 `strata scan` 认不出，由 `catalog.nemochonk_gguf` 按文件名补上。

- Strata 的数据目录必须在 `components\control\` 之外（`bootstrap.ensure_data_dir`），否则 Control 升级会删掉预处理数据。

- `setup.py` 把运行配置写在 Control 目录；`migrate_configs` 不覆盖 `install\` 里的同名文件。重新生成已添加模型的配置时，要手动覆盖 `install\` 那份。

## 验证

不写单元测试，做功能测试：设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333` 后启动 exe，用 Playwright `connect_over_cdp` 操作真实窗口并截图。CSP 不影响 `page.evaluate`，但 `wait_for_function` 传字符串会走 `eval`。
测试会启停模型，先确认显卡没在被别人用。`connect` 只测预览和 `--check`，不要对真实配置做 `--write`。
模拟全新机器：把 `LOCALAPPDATA`、`APPDATA` 指向空目录，并在其中的 `Strata\app-settings.json` 里把 `data_dir` 指到沙箱。不要改 `USERPROFILE`（WebView2 会不开调试端口）。测前停掉真实的模型服务，`find_servers()` 不区分目录。
