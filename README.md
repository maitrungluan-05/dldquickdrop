# DLD QuickDrop (v2.0.0)

**DLD QuickDrop** is an open-source, local-first, privacy-first **bidirectional** file transfer system between **iPhone ↔ Windows PC** over your local Wi-Fi network — with **Zero-Config mDNS (`.local`) discovery**, no cloud storage, no account registration, and no automatic photo library syncing.

## Key Features

- **Zero-Config LAN Discovery (`dld-quickdrop.local`):** Automatically broadcasts an mDNS / Bonjour service on your Wi-Fi network so your iPhone resolves `http://dld-quickdrop.local:8765` natively — even when your router assigns a new IPv4 address via DHCP after a PC reboot (with live LAN IPv4 fallback always displayed).
- **Two-Way Transfer:**
  - **iPhone → Windows PC:** Send photos, videos, and files directly from the iOS Photos Share Sheet (Apple Shortcuts) or Safari PWA Web App.
  - **Windows PC → iPhone:** Drag-and-drop or browse files in the Windows Desktop Dashboard (**Send to iPhone**), preview images, send to a paired iPhone, and receive via 1-tap Safari **Accept & Download** or 1-tap **Receive from PC** Apple Shortcut.
- **Zalo-Style Smart Image Compression:**
  - **Original Mode:** Exact byte-for-byte preservation.
  - **Optimized HD Mode:** Auto-rotates EXIF orientation, caps long-edge (default `2560px`), encodes progressive JPEG / WebP, strips bulky metadata, and displays exact MB saved (`50.2 MB → 15.1 MB`). Videos and documents remain untouched.
- **Built-in Windows Integration:**
  - Persistent SQLite database (`%LOCALAPPDATA%\DLD-QuickDrop\data\quickdrop.db`) keeps paired devices and tokens across restarts.
  - Built-in **Auto-start silently with Windows** toggle (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`) and 1-click **Configure LAN Firewall** in Settings.

## Quick Start

### Option A: Run Compiled Windows App
1. Download/extract the `DLDQuickDrop` release folder and launch `DLDQuickDrop.exe`.
2. In **Settings**, click **Configure LAN Firewall** (allows Private Wi-Fi traffic on TCP `8765`) and enable **Auto-start DLD QuickDrop silently when Windows starts** if desired.
3. On your iPhone Camera, scan the Dashboard QR code (`http://dld-quickdrop.local:8765/setup?code=...`) to pair once.

### Option B: Run from Source (Python 3.11+)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run.ps1
```

Optional environment overrides can be copied from [`.env.example`](.env.example) to `.env`.

## Documentation

- [Hướng dẫn sử dụng chi tiết (Tiếng Việt)](HUONG_DAN_SU_DUNG.md)
- [Installation Guide](INSTALLATION.md)
- [iOS Shortcut & Two-Way Setup](IOS_SHORTCUT_SETUP.md)
- [User Guide](docs/USER_GUIDE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Security Model](docs/SECURITY.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Changelog](CHANGELOG.md)
