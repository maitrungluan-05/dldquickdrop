$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    $PyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"
    if (-not (Test-Path $PyInstaller)) {
        Write-Error "PyInstaller not found in .venv. Run scripts\install.ps1 first."
    }

    # Stop any running DLDQuickDrop instance so binary/logs are unlocked
    $running = Get-Process -Name "DLDQuickDrop" -ErrorAction SilentlyContinue
    if ($running) {
        $running | Stop-Process -Force -ErrorAction SilentlyContinue
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 100
            if (-not (Get-Process -Name "DLDQuickDrop" -ErrorAction SilentlyContinue)) { break }
        }
    }

    $DistApp = Join-Path $Root "dist\DLDQuickDrop"
    $BackupDir = Join-Path $Root "dist\.preserve_backup"
    if (Test-Path $BackupDir) {
        Remove-Item -Recurse -Force $BackupDir
    }

    # Preserve user database, received files, and logs across PyInstaller COLLECT rebuilds
    $PreservedNames = @("data", "received", "logs")
    if (Test-Path $DistApp) {
        foreach ($name in $PreservedNames) {
            $src = Join-Path $DistApp $name
            if (Test-Path $src) {
                New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
                Move-Item -Path $src -Destination (Join-Path $BackupDir $name)
            }
        }
    }

    try {
        & $PyInstaller --noconfirm --clean "scripts\dld_quickdrop.spec"
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    } finally {
        if (Test-Path $BackupDir) {
            New-Item -ItemType Directory -Force -Path $DistApp | Out-Null
            foreach ($name in $PreservedNames) {
                $bak = Join-Path $BackupDir $name
                $dst = Join-Path $DistApp $name
                if ((Test-Path $bak) -and (-not (Test-Path $dst))) {
                    Move-Item -Path $bak -Destination $dst
                }
            }
            Remove-Item -Recurse -Force $BackupDir -ErrorAction SilentlyContinue
        }
    }

    Write-Host "Build completed: dist\DLDQuickDrop\DLDQuickDrop.exe" -ForegroundColor Green
} finally {
    Pop-Location
}
