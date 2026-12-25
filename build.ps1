# 打包成单个 exe: powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { uv venv .venv --python 3.12 }
uv pip install --python .venv\Scripts\python.exe -r requirements.txt pyinstaller
& .venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --windowed --name RH-Strata --icon strata.ico `
    --add-data "ui;ui" --add-data "cfgtool.py;." --add-data "strata.ico;." --hidden-import pystray._win32 strata_app.pyw
if ($LASTEXITCODE) { exit $LASTEXITCODE }
