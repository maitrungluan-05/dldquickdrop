$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            uv venv .venv --python 3.13
        } else {
            python -m venv .venv
        }
    }
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv pip install --python .venv\Scripts\python.exe -r requirements.txt
    } else {
        .\.venv\Scripts\python.exe -m pip install --upgrade pip
        .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    }
    Write-Host "DLD QuickDrop dependencies installed successfully." -ForegroundColor Green
} finally {
    Pop-Location
}
