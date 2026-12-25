# RH-Strata

[Strata](https://github.com/Niko1221/Strata) 的 Windows 控制台：一个窗口加一个托盘图标，切换本地模型、改参数、接入编程工具、自动升级。非 Strata 官方项目。

![概览](docs/overview.png)

## 下载

到 [Releases](../../releases) 下载 `RH-Strata.exe`，单文件，双击运行。

前提：

- Windows 10/11，NVIDIA 显卡
- 已安装 Strata（`%LOCALAPPDATA%\Strata\components` 存在），并至少装好一个模型
- WebView2 运行时（Windows 11 自带）
- 可选：Tailscale。装了就监听 Tailscale IP，没有则只监听 `127.0.0.1`

服务以 `--no-api-key` 启动，端口 8080：同一 tailnet 里的设备都能访问。

## 功能（面向程序员）

| 页面 | 做什么 | 背后用的是 |
|---|---|---|
| 概览 | 实时 tok/s 曲线、GPU 占用/温度/功耗、最近请求的缓存复用和耗时 | `GET /metrics`、`nvidia-smi` |
| 模型 | 一键启动、切换、停止；只显示文件齐全的模型；添加多个扫描目录，把识别出的模型加进列表或移除（认不出的记到 `model-scan.log`） | `serve/server.py`、`strata scan`、`setup.py --no-start` |
| 顶栏 | 释放显存 / 重新加载（服务不退，打游戏或跑别的模型时用） | `POST /unload`、`/load` |
| 参数 | 上下文长度、KV 精度、思考强度、采样默认值、显存预留、空闲卸载等；保存前备份，可恢复 | Strata 的 `serve/runconfig.py` 校验 |
| 调优（暂未完善） | 看计划、快速/深度调优、取消、停用结果。在 0.1.94 上对部分 Qwen4 自定义模型会失败 | `strata tune auto`、`strata presets` |
| 接入工具 | OpenAI / Anthropic 地址和示例代码；claude-code、codex、opencode、cline、pi、omp、hermes、openclaw 的配置预览、连通性实测、写入 | `strata connect` |
| 测速 | 三个固定场景的生成/读取速度和首字时间，保留历史对比 | 响应里的 `timings` |
| 日志 | 实时日志、过滤、默认隐藏模型原始输出 | `strata-server.log` |
| 更新 | 每天检查；空闲时自动升级引擎和 Control；可回退引擎 | `strata update`、`strata components rollback` |

注意：给 `claude-code` 点「写入配置」会修改 `~/.claude/settings.json`，之后 Claude Code 会改用本地模型。

### Strata 还有、但没做进界面的

这些请直接用 `strata` 命令行：`bench run/compare`（完整基准协议）、`launch`（下载新模型）、`models` / `scan` / `downloads`、`profile`、`runtime`（后台托管实例）、`monitor`（终端监控）、`ops`，以及 `--parallel`、多 GPU、LAN/Cloudflare 访问和 MCP。

## 从源码运行 / 打包

需要 [uv](https://docs.astral.sh/uv/)。

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1      # 生成 dist\RH-Strata.exe
.venv\Scripts\pythonw.exe strata_app.pyw                # 直接跑源码
.venv\Scripts\python.exe strata_core.py list            # 命令行: list|start|stop|status|check|upgrade
```

## 数据放在哪

`<Strata 数据目录>\launcher\`：设置、`launcher.log`、升级日志、测速记录、升级前的配置备份。
模型配置会复制到 `%LOCALAPPDATA%\Strata\install\`，这样 Strata 升级删掉旧版本目录时不会丢。
