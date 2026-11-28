$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Exe = Join-Path $Root "dist\DLDQuickDrop\DLDQuickDrop.exe"
$PyW = Join-Path $Root ".venv\Scripts\pythonw.exe"
$Entry = Join-Path $Root "run_app.py"

if (Test-Path $Exe) {
    Start-Process -FilePath $Exe -WorkingDirectory (Split-Path $Exe)
} elseif (Test-Path $PyW) {
    Start-Process -FilePath $PyW -ArgumentList "`"$Entry`"" -WorkingDirectory $Root
} else {
    Write-Error "Neither compiled EXE nor .venv\Scripts\pythonw.exe found. Run scripts\install.ps1 first."
}
