# 打包成单个 exe: powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
uv sync
if ($LASTEXITCODE) { exit $LASTEXITCODE }
uv run python packaging\fetch_strata.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$root = (Get-Location).Path
uv run pyinstaller --noconfirm --clean --onefile --windowed --name RH-Strata --specpath build `
    --icon "$root\src\rh_strata\resources\strata.ico" --paths "$root\src" --hidden-import pystray._win32 `
    --add-data "$root\src\rh_strata\resources;rh_strata\resources" --add-data "$root\build\vendor;vendor" --add-data "$root\THIRD_PARTY_NOTICES.md;." `
    packaging\entry.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
