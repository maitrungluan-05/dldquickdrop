# Changelog

## [2.0.0] - 2026-11-28

### Added
- **Zero-Config LAN Discovery (mDNS / Bonjour):**
  - Broadcasts `_http._tcp.local.` via `zeroconf` (`app/core/mdns.py`) so iPhone Shortcuts and Safari resolve `http://dld-quickdrop.local:8765` natively across DHCP IP changes, with automatic `-2..-10` conflict fallback and live IPv4 fallback display.
- **Built-in Windows Integration & Open-Source Cleanliness:**
  - Unified persistent storage in `%LOCALAPPDATA%\DLD-QuickDrop\data\quickdrop.db` (configurable via `.env` / `DLD_DATA_DIR`), `.env.example`, and built-in **Auto-start silently with Windows** (`HKCU\...\Run`) + **Configure LAN Firewall** controls in Settings and `/api/v1/system/*`.
- **Bidirectional Transfer (Windows PC → iPhone):**
  - New `OutboundService` (`app/services/outbound_service.py`) and API routes (`app/api/routes_outbound.py`) supporting pending approval, accept with short-lived download tokens (`dlddl_...`), decline, cancel, authenticated previews, and chunked streaming downloads.
  - Authenticated device WebSocket (`/api/v1/device/ws`) for instant iPhone notifications of incoming PC transfers.
  - New **Send to iPhone** tab in Windows Desktop UI (`desktop/ui/send_view.py`) with drag-and-drop, file browser, image previews, paired iPhone selector, Original vs. Optimized HD toggle, live outbound progress, and cancel button.
  - Upgraded iPhone PWA Web App (`frontend/index.html`, `frontend/js/app.js`) with **Send to PC** / **Receive from PC** mode tabs, pending badge, Accept/Decline approval cards, authenticated previews, single & multi-file downloads, and native iOS Share Sheet support (`navigator.share`).
- **Zalo-Style Smart Image Compression:**
  - New `app/services/image_processor.py` supporting HEIC/HEIF, JPEG, PNG, WebP, BMP, and TIFF.
  - Auto-applies EXIF orientation, caps long-edge (configurable `1280–4096px`, default `2560px`), saves progressive JPEG / WebP (alpha-aware), enforces anti-bloat guard, and leaves videos/documents untouched.
  - Works in both directions (`iPhone → PC` via `?quality_mode=original|optimized` or Dashboard default, and `PC → iPhone` via Send tab toggle).
- **Database Migration v2:**
  - Preserves existing v1 rows while adding `direction`, `source_device`, `destination_device`, `quality_mode`, `original_size_bytes`, `compression_ratio`, `completed_at`, and `download_tokens`.

## [1.0.0] - 2026-11-28

### Added
- Initial release with iPhone → Windows streaming receiver, QR pairing, Safari PWA fallback, PySide6 Dashboard, custom Photos folder support, Windows executable packaging, and automated test suite.
