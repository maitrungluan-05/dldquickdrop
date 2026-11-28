# Installation Guide (Windows 10 / 11)

## Option A: Standalone Windows Executable

1. Build or extract `dist\DLDQuickDrop\`.
2. Double-click `dist\DLDQuickDrop\DLDQuickDrop.exe` to start the receiver (no terminal window required).
3. Open **Settings** inside DLD QuickDrop:
   - Click **Configure LAN Firewall** to allow inbound Private Wi-Fi traffic on TCP `8765`.
   - Enable **Auto-start DLD QuickDrop silently when Windows starts** to register silent startup in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.
4. Optional: Create Desktop and Start Menu shortcuts:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\create_shortcut.ps1
   ```

## Option B: Run from Python Source

**Prerequisites:** Windows 10/11 and Python 3.11+.

```powershell
# 1. Install isolated virtual environment and dependencies
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1

# 2. Launch Desktop GUI without leaving a terminal window open
powershell -ExecutionPolicy Bypass -File .\scripts\run.ps1

# Or run headless receiver only (CLI/server mode)
powershell -ExecutionPolicy Bypass -File .\scripts\run_headless.ps1
```

Optional configuration overrides can be placed in `.env` (see `.env.example`).

## Persistent Data Location

- Paired devices, transfer history, and settings are stored locally at `%LOCALAPPDATA%\DLD-QuickDrop\data\quickdrop.db` (or `DLD_DATA_DIR` if customized).
- Received files default to `./received/` (customizable in Dashboard/Settings).

## Building the Executable Yourself

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
```

Output: `dist\DLDQuickDrop\DLDQuickDrop.exe`.

## Uninstallation

1. Open **Settings**, uncheck **Auto-start DLD QuickDrop silently when Windows starts**, and click **Save & Apply Settings**.
2. Quit **DLD QuickDrop** from the System Tray icon (`Right-click → Quit DLD QuickDrop`).
3. Remove the Windows Firewall rule if added:
   ```powershell
   Remove-NetFirewallRule -DisplayName "DLD QuickDrop LAN Receiver (TCP 8765)"
   ```
4. Delete `%LOCALAPPDATA%\DLD-QuickDrop` (if you want to remove pairing/history data) and move `./received/` before deleting the app folder.
