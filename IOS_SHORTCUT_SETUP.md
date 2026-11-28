# iOS Shortcut & Two-Way Transfer Guide

DLD QuickDrop uses **Zero-Config mDNS (`dld-quickdrop.local`)** so your iPhone Shortcuts and Safari PWA keep working automatically even if your router changes your PC's DHCP IP address after a reboot.

---

## Step 1: Pair Your iPhone via QR Code (One-Time)

1. Open **DLD QuickDrop** on Windows and ensure **Receiver Online** is shown (`http://dld-quickdrop.local:8765`).
2. Scan the QR code with the iPhone **Camera** app and tap the Safari link (`/setup?code=...`).
3. Your iPhone pairs once and shows your **Upload Endpoint**, **Authorization Header (`Bearer dld_...`)**, **Receive Shortcut URL**, and a **Fallback LAN IP** (in case your router blocks mDNS).

---

## Step 2: Send Photos & Videos (iPhone → Windows PC)

### Option A: Apple Shortcuts (Photos → Share → DLD QuickDrop)
1. Open **Shortcuts** → tap **+** → name it **DLD QuickDrop**.
2. Tap **(i)** at bottom → enable **Show in Share Sheet** (Images, Media, Files).
3. Add **Repeat with Each** (*Shortcut Input*) → inside add **Get Contents of URL**:
   - **URL:** `http://dld-quickdrop.local:8765/api/v1/upload` *(or append `?quality_mode=optimized` for Smart HD Compression)*
   - **Method:** `POST`
   - **Headers:** `Authorization` = `Bearer <your-device-token>`
   - **Request Body:** `Form` → File field `file` = **Repeat Item**
4. Below *End Repeat*, add **Show Notification**.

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
