# 第三方组件

## Strata

发布的 `RH-Strata.exe` 内置了 Strata 的 Control 组件（版本见 `packaging/strata.lock.json`，原样来自官方 Release），
引擎由它在运行时从官方签名源下载。项目地址: https://github.com/Niko1221/Strata

```
MIT License

Copyright (c) 2026 Niko1221 and the Strata contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Control 组件内的 Python 及其依赖按各自的许可分发，许可文件在组件目录内。

## Python 依赖

[pywebview](https://github.com/r0x0r/pywebview) (BSD-3-Clause)、[pystray](https://github.com/moses-palmer/pystray) (LGPL-3.0)、
[Pillow](https://github.com/python-pillow/Pillow) (MIT-CMU)、[psutil](https://github.com/giampaolo/psutil) (BSD-3-Clause)。
