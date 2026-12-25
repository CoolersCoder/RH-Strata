# Muse-Glimmer 1.5 30B 提速记录

目标：让输出最快。环境：RTX 4080 SUPER 16 GB、64 GB 内存、Strata 引擎 0.1.94，模型 GSQ-RCO-IQ3_XXS，上下文 128K，视觉走 CPU。

## 结论

打开 DFlash-2 投机解码。缺 drafter 文件时 Strata 会静默关掉它（运行配置里没有 `--draft`，引擎日志是 `draft=0`）。

| 场景（`max_tokens=700`, `temperature=0`） | 之前 tok/s | 之后 tok/s |
|---|---|---|
| 写代码 | 56 | 97–111 |
| 改写已有代码 | 75 | 120–131 |
| 中文长文 | 54 | 76–79 |

显存占用约 14.5 / 16 GB。

## 步骤

1. 从 [meta-models/Muse-Glimmer-1.5-30B-GGUF](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF) 下载
   `dflash-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf`（1,883,980,192 字节），放在模型文件旁边。
   SHA-256: `f60ab6dee1087d830cea161e8b9aa0190fe4e1dd857a78caa892aa2664f461d2`
   - Strata 默认要的 `dflash-...-Q4_K.gguf` 在它固定的版本地址上返回 404，INT4 版同样被支持。
2. 停掉模型，让 Strata 重新生成运行配置（在当前 Control 目录下，用它自带的 Python）：

   ```powershell
   $env:STRATA_CONTROL_INSTALL = "1"
   .\python\python.exe setup.py --setup --no-start --yes --family glimmer --model <build> --gguf-dir <模型文件完整路径>
   ```

   输出里应有 `drafting (DFlash-2): on`。
3. 这个模型已经添加过的话：新配置写在 Control 目录，而生效的是 `%LOCALAPPDATA%\Strata\install\` 里的旧配置。
   先备份，再用新的覆盖（`cwd` 指向当前 Control 目录，`log` 指向 `install\`）。
   还没添加过的话不用管：drafter 放好后在模型页点「添加」即可（这条路径未实测）。
4. 启动后引擎日志应为 `draft=1`。

## 试过但没采用

- `strata tune auto --use coding --plan`：这台机器上没有其他值得试的项。会轻微改变回答内容的项默认不试。
- 引擎参数 `--draft-k` 4 / 8 / 15：15 在代码场景有时更快，但复测差异在波动范围内（同一配置两次可差 20%），保持默认。

## 没测

- 长上下文下的速度。
- 减少思考强度对总耗时的影响（不提高 tok/s，但可能明显缩短等待）。
