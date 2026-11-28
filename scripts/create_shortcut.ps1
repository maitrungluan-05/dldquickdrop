$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Exe = Join-Path $Root "dist\DLDQuickDrop\DLDQuickDrop.exe"
$PyW = Join-Path $Root ".venv\Scripts\pythonw.exe"
$Icon = Join-Path $Root "frontend\assets\icon.ico"

if (Test-Path $Exe) {
    $Target = $Exe
    $Args = ""
    $WorkDir = Split-Path $Exe
} elseif (Test-Path $PyW) {
    $Target = $PyW
    $Args = "`"$(Join-Path $Root 'run_app.py')`""
    $WorkDir = $Root
} else {
    Write-Error "Build executable or install venv first."
}

$Wsh = New-Object -ComObject WScript.Shell
foreach ($Dir in @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs")
)) {
    $LnkPath = Join-Path $Dir "DLD QuickDrop.lnk"
    $Shortcut = $Wsh.CreateShortcut($LnkPath)
    $Shortcut.TargetPath = $Target
    $Shortcut.Arguments = $Args
    $Shortcut.WorkingDirectory = $WorkDir
    if (Test-Path $Icon) {
        $Shortcut.IconLocation = $Icon
    }
    $Shortcut.Save()
    Write-Host "Created shortcut: $LnkPath"
}
