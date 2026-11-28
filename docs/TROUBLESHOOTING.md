# Troubleshooting Guide

## 1. iPhone Cannot Resolve `dld-quickdrop.local`
- **Verify mDNS Status:** On the Windows Dashboard, verify the status bar shows `mDNS: dld-quickdrop.local`. In **Settings**, confirm **Enable Zero-Config mDNS (.local) discovery** is checked.
- **Same Wi-Fi & No Client Isolation:** Both devices must be on the same Wi-Fi SSID (avoid Guest Wi-Fi with AP/Client Isolation).
- **Fallback IP:** Some corporate or strict mesh routers block multicast DNS (`UDP 5353`). In that case, use the **Fallback LAN IP Endpoint** displayed on the Dashboard and iPhone `/setup` page.
- **iOS Local Network Permission:** On iPhone, check *Settings → Privacy & Security → Local Network* and ensure **Shortcuts** and **Safari** are allowed.

## 2. Windows Firewall Blocking LAN Connections
- Go to **Settings** inside DLD QuickDrop and click **Configure LAN Firewall** (approve the Windows UAC prompt).
- Ensure your Windows Wi-Fi network profile is set to **Private** (Windows Settings → Network & internet → Wi-Fi → Properties → Network profile type: **Private**).

## 3. "Receiver Offline" or Port Already in Use
- Change **Listening Port** in **Settings** (e.g., `8766`), click **Save & Apply Settings**, and click **Configure LAN Firewall** for the new port.

## 4. "Pairing code has expired" or "already been used"
- QR codes are single-use and expire after 5 minutes (configurable). Click **Generate New QR** on the Dashboard.

## 5. Logs for Diagnostics
- Logs are written to `logs/quickdrop.log` with automatic secret/token redaction.
