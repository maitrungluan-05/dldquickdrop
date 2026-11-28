# Security Model & Limitations (v2.0)

## Bidirectional Security Controls

1. **Explicit Consent in Both Directions:**
   - **iPhone → PC:** Zero background photo library scanning; transfers happen only when triggered by Share Sheet or Web App.
   - **PC → iPhone:** Files staged on Windows remain `pending` and **cannot be downloaded** (`403 APPROVAL_REQUIRED`) until the paired iPhone explicitly taps **Accept**.
2. **Authenticated Endpoints & Device Isolation:**
   - Every upload, WebSocket (`/api/v1/device/ws`), outbound listing, preview, accept/decline, and download endpoint requires valid authentication.
   - Outbound transfers are strictly bound to `device_id` — Device B cannot view, accept, preview, or download transfers sent to Device A (`403`).
3. **Short-Lived Download Authorization:**
   - Accepting an outbound transfer issues a 10-minute CSPRNG download token (`dlddl_...`, stored as SHA-256 hash in `download_tokens`).
   - Cancelling a transfer on Windows, declining on iPhone, or revoking/disconnecting the device immediately invalidates download tokens and aborts active streams.
4. **File & Path Safety:**
   - Both inbound and outbound paths validate extensions against allowlist/blocklist (`.exe`, `.bat`, `.ps1`, `.vbs`, `.lnk`, etc.) and inspect first 64 magic bytes (`MZ`, `\x7fELF`, Mach-O, `.lnk`).
   - Log redaction (`TokenRedactionFilter`) scrubs Bearer tokens, `dld_...`, `dlddl_...`, `code=`, `dl_token=`, and `X-Local-Admin-Key`.

## Known Scope / LAN HTTP Trade-off
- LAN HTTP remains the default transport so iOS Camera QR pairing + Shortcuts work immediately without requiring manual Root CA trust installation on iOS. Use only on trusted Private Wi-Fi networks.
