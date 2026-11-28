$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error ".venv\Scripts\python.exe not found. Run scripts\install.ps1 first."
}
Push-Location $Root
try {
    & $Py run_app.py --headless @args
} finally {
    Pop-Location
}
