# RH-Strata

[Strata](https://github.com/Niko1221/Strata) 的 Windows 控制台：一个窗口加一个托盘图标，切换本地模型、改参数、接入编程工具、自动升级。非 Strata 官方项目。

![概览](docs/overview.png)

## 安装和使用

不需要预先安装 Strata、Python 或其他东西。

1. 到 [Releases](../../releases) 下载 `RH-Strata.exe`，放到任意固定位置，双击运行。
   没有代码签名，Windows 可能拦一下：点「更多信息」→「仍要运行」。
2. 首次运行会自动装好内置的 Strata（几秒到一分钟）。
3. 打开「模型」页 →「添加目录」，选你放模型文件的文件夹。
4. 在识别出的模型后面点「添加」，再点「启动」。

某类模型**第一次添加时需要联网**：按显卡自动下载对应引擎（约 550 MB）和少量辅助文件。模型文件要自己下载。

### 电脑要求

- Windows 10/11 x64
- NVIDIA 显卡，驱动 580.65 或更新（程序会检查并提示）
- WebView2 运行时（Windows 11 自带；缺少时程序会打开下载页）
- 显存和内存取决于模型
- 可选：Tailscale。装了就监听 Tailscale IP，没有则只监听 `127.0.0.1`

服务以 `--no-api-key` 启动，端口 8080：同一 tailnet 里的设备都能访问。

已经装过 Strata 的电脑会直接沿用现有安装，不覆盖、不降级。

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

## 提速记录

- [Muse-Glimmer 1.5 30B：开 DFlash-2 投机解码，写代码速度约翻倍](docs/tuning-glimmer.md)

## 开发

需要 [uv](https://docs.astral.sh/uv/)。

```powershell
uv sync                                                        # 装依赖
uv run python packaging\fetch_strata.py                        # 下载并校验要内置的 Strata Control
uv run python -m rh_strata                                     # 直接跑源码
uv run python -m rh_strata.cli list                            # 命令行: list|start|stop|status|check|upgrade
uv run ruff check src packaging
powershell -ExecutionPolicy Bypass -File packaging\build.ps1   # 生成 dist\RH-Strata.exe
```

```
src/rh_strata/
  app/          窗口、托盘、控制器、给页面调用的 Api
  features/     各功能页的逻辑: 模型清单、参数、接入、测速、监控
  strata/       和 Strata 打交道: 首次安装、配置、服务进程、升级
  resources/    web 界面 (按页面拆分)、图标、cfgtool.py
packaging/      打包脚本和固定版本的 Strata 锁文件
```

第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 数据放在哪

`<Strata 数据目录>\launcher\`：设置、`launcher.log`、升级日志、测速记录、升级前的配置备份。
模型配置会复制到 `%LOCALAPPDATA%\Strata\install\`，这样 Strata 升级删掉旧版本目录时不会丢。

## 许可证

[Apache License 2.0](LICENSE)。可以自由使用、fork、修改和商用。再分发时需要：

- 附带 [LICENSE](LICENSE)，并保留 [NOTICE](NOTICE) 里的署名（注明出自本项目）
- 在改过的文件里说明做过修改

内置的 Strata 是另一个项目（MIT），见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
