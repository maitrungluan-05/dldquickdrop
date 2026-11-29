# iOS Shortcut & Two-Way Transfer Guide

DLD QuickDrop uses **Zero-Config mDNS (`dld-quickdrop.local`)** so your iPhone Shortcuts and Safari PWA keep working automatically even if your router changes your PC's DHCP IP address after a reboot.

---

## Step 1: 1-Tap Zero-Config Setup (Recommended)

1. Open **DLD QuickDrop** on Windows and ensure **Receiver Online** is shown (`http://dld-quickdrop.local:8765`).
2. Scan the QR code with the iPhone **Camera** app to open `/setup?code=...` (auto-pairs in 1 second).
3. On the paired page, install both ready-made iCloud Shortcuts once:
   - **Send (iPhone → PC — `DLD QuickDrop`):** https://www.icloud.com/shortcuts/725a987f70404d0c88237c4c6081879f
   - **Receive & Save Config (PC → iPhone — `Nhận DLD QuickDrop`):** https://www.icloud.com/shortcuts/ec8bb834639446908c85e6113285720d
4. Tap **"⚡ Tự động lưu kết nối vào iPhone"** on `/setup` — it passes the full `/api/v1/pair/config.json?token=...` URL directly to **Nhận DLD QuickDrop** via `shortcuts://run-shortcut?name=Nh%E1%BA%ADn%20DLD%20QuickDrop&input=text&text=...` so the real `config.json` file is fetched and saved directly into `iCloud Drive/Shortcuts/DLDQuickDrop/config.json` with zero manual file moving (a compact **"📥 Tải thủ công config.json"** button is also available below as fallback).

---

## Step 2: Send Photos & Videos (iPhone → Windows PC)

### Option A: Apple Shortcuts (Photos → Share → DLD QuickDrop)
- After Step 1, select any photos/videos/files → tap **Share** → **DLD QuickDrop**.
- *(Manual fallback if building from scratch)*: Open **Shortcuts** → **Show in Share Sheet** → **Repeat with Each** → **Get Contents of URL** (`POST http://dld-quickdrop.local:8765/api/v1/upload`, `Authorization: Bearer <token>`, Form File `file` = `Repeat Item`).

### Option B: Safari PWA (`http://dld-quickdrop.local:8765/`)
- Open the **Send to PC** tab, pick **Original Quality** or **Optimized HD (Save MB)**, select multiple photos/videos/files, and tap **Send to PC**.

---

## Step 3: Receive Files (Windows PC → iPhone)

### Option A: 1-Tap "Receive from PC" Shortcut (Saves straight to Apple Photos)
1. Create a Shortcut named **Receive from PC**.
2. Add **Get Contents of URL**:
   - **URL:** `http://dld-quickdrop.local:8765/api/v1/outbound/shortcut/pull`
   - **Method:** `POST`
   - **Headers:** `Authorization` = `Bearer <your-device-token>`
3. Add **Get Dictionary Value** (Key: `files`, Dictionary: *Contents of URL*).
4. Add **Repeat with Each** (*Dictionary Value*):
   - **Get Dictionary Value** (Key: `download_url`, Dictionary: *Repeat Item*)
   - **Get Contents of URL** (URL: *Dictionary Value*, Method `GET`)
   - **Save to Photo Album** (*Contents of URL*)
5. Add this Shortcut to your iPhone Home Screen for 1-tap saving into Photos.

### Option B: Safari PWA (`Receive from PC` Tab)
- When Windows sends files, Safari automatically switches to **Receive from PC** (or scan the inline QR on Windows).
- Tap **Accept & Download** (1 tap approves and downloads immediately), then tap **Save to Photos** (or open via Safari Downloads → Share → **Save Image** / **Save Video**).

---

## Step 4: Instant Push Alerts via ntfy + iOS Automation (Optional)

1. On Windows Dashboard → **Settings** → **iPhone Push Notifications (ntfy)**:
   - Click **Generate Random Topic** (creates a private `https://ntfy.sh/dld-quickdrop-...` channel).
   - Check **Notify iPhone when sending files**, click **Save & Apply Settings**, and test with **Send Test**.
2. On your iPhone, install the free **ntfy** app from the App Store, tap **+**, and subscribe to the **Topic Name** shown in Settings (or on the Pair Device `/setup` page).
3. Whenever you click **Send to iPhone** on Windows, your iPhone receives a high-priority `DLD QuickDrop` alert showing the file count and total MB. Run your **Receive from PC** Shortcut from Lock Screen / Back Tap / iOS Automation to pull and save straight to Apple Photos.
