# Hướng Dẫn Sử Dụng DLD QuickDrop (v2.0.0)

**DLD QuickDrop** là hệ thống truyền file 2 chiều (**iPhone ↔ Windows PC**) qua mạng Wi-Fi nội bộ (LAN), ưu tiên sự riêng tư, không qua cloud, không cần tài khoản và hỗ trợ **Zero-Config mDNS (`.local`)** để kết nối bền vững sau khi tắt/mở lại máy tính.

---

## 1. Yêu cầu hệ thống

- **Windows PC:** Windows 10 hoặc Windows 11 (64-bit).
- **iPhone / iPad:** iOS 15+ (có ứng dụng **Shortcuts / Phím tắt** và **Safari**; cài thêm ứng dụng miễn phí **ntfy** nếu muốn nhận thông báo đẩy khi PC gửi file).
- **Mạng:** Windows PC và iPhone kết nối **cùng một mạng Wi-Fi / LAN nội bộ** (hồ sơ mạng trên Windows nên đặt ở chế độ **Private**).

---

## 2. Cài đặt & Khởi chạy trên Windows

### Cách A: Dùng bản đóng gói (`DLDQuickDrop.exe`)
1. Giải nén thư mục phát hành `DLDQuickDrop` (ví dụ trong `dist\DLDQuickDrop\`).
2. Nhấp đúp `DLDQuickDrop.exe` để mở giao diện chính.

### Cách B: Chạy từ mã nguồn (Python 3.11+)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run.ps1
```

### Thiết lập 1 lần trong tab **Settings**
1. Mở tab **Settings** trên ứng dụng Windows:
   - Bấm **Configure LAN Firewall** để mở cổng TCP `8765` cho mạng nội bộ (cho phép iPhone kết nối vào PC).
   - Tích chọn **Auto-start DLD QuickDrop silently when Windows starts** và **Start minimized in Windows System Tray** nếu muốn ứng dụng tự chạy ngầm mỗi khi bật máy mà không hiện cửa sổ CMD đen.
   - *(Tùy chọn)* Chọn **Save Directory** hoặc **Photos Folder (Optional)** nếu muốn lưu ảnh sang thư mục / ổ đĩa khác.
   - Bấm **Save & Apply Settings**.
2. **Kết nối không lo đổi IP (`dld-quickdrop.local`):**
   - Ứng dụng tự phát quảng bá tên miền nội bộ `http://dld-quickdrop.local:8765` kèm địa chỉ IP LAN dự phòng (hiển thị ở thanh trạng thái trên **Dashboard**).
   - Danh sách thiết bị đã ghép nối và token được lưu vĩnh viễn tại `%LOCALAPPDATA%\DLD-QuickDrop\data\quickdrop.db`, không bị mất khi khởi động lại máy.

---

## 3. Ghép nối iPhone lần đầu (Quét QR 1 lần duy nhất)

## 3. Ghép nối iPhone Zero-Config 1 chạm (Không cần copy-paste thủ công)

1. Đảm bảo **Dashboard** trên Windows hiển thị **Receiver Online**.
2. Mở **Camera** trên iPhone và quét **mã QR** trên Dashboard Windows → mở Safari (`/setup?code=...`, hệ thống tự động ghép nối).
3. Ngay trên trang web vừa mở, làm theo đúng 3 bước gọn nhẹ:
   - **Bước 1 — Cài sẵn 2 Phím tắt iCloud (chỉ làm 1 lần đầu):**
     - Phím tắt 1 (**DLD QuickDrop** — Gửi iPhone → PC): https://www.icloud.com/shortcuts/725a987f70404d0c88237c4c6081879f
     - Phím tắt 2 (**Nhận DLD QuickDrop** — Nhận PC → iPhone & Tự lưu cấu hình): https://www.icloud.com/shortcuts/ec8bb834639446908c85e6113285720d
   - **Bước 2 — Bấm nút `⚡ Tự động lưu kết nối vào iPhone`:**
     - Trình duyệt gửi trực tiếp link tải `/api/v1/pair/config.json?token=...` vào Phím tắt **Nhận DLD QuickDrop** (`shortcuts://run-shortcut?...`) để tải và lưu tự động file `config.json` chuẩn vào `iCloud Drive/Shortcuts/DLDQuickDrop/config.json` (không bị đổi thành `.txt`, không cần thao tác thủ công ở app Tệp).
     - *(Dự phòng)* Có nút phụ **`📥 Tải thủ công config.json`** ngay bên dưới nếu bạn muốn tải rời file `.json`.
   - **Bước 3 — Dùng ngay:** chọn nhiều ảnh, video hoặc tài liệu trên iPhone → bấm **Chia sẻ** → chọn **DLD QuickDrop** để gửi sang PC; hoặc chạy **Nhận DLD QuickDrop** để tải file từ PC về thư viện Ảnh.

*(Phần **Chi tiết kỹ thuật & Copy thủ công (Dự phòng)** vẫn có sẵn dạng thu gọn ở cuối trang ghép nối `/setup` hoặc `/pair` nếu bạn cần xem Token/URL chi tiết.)*

---

## 4. Gửi ảnh / video / file từ iPhone → Windows PC

### Thiết lập thư mục lưu & chất lượng nén ảnh trên PC
- Trên **Dashboard**, bấm **Choose Photos Folder** để chọn nhanh thư mục lưu riêng cho ảnh nhận từ iPhone.
- Ở mục **Default Transfer Quality**, chọn 1 trong 2 chế độ:
  - **Original Quality:** Giữ nguyên gốc 100% từng byte.
  - **Optimized HD (Save MB):** Nén thông minh kiểu Zalo (giảm ~65–75% dung lượng ảnh lớn, tự động xoay đúng chiều EXIF; video, PDF, ZIP và tài liệu vẫn giữ nguyên gốc).

### Cách 1: Dùng Phím tắt iCloud `DLD QuickDrop` (Khuyên dùng)
1. Đã cài ở Bước 1 từ link https://www.icloud.com/shortcuts/725a987f70404d0c88237c4c6081879f và đã chạy **⚡ Tự động lưu kết nối vào iPhone**.
2. Vào Ảnh / Tệp → chọn nhiều ảnh/video → bấm nút **Chia sẻ (Share)** → chọn **DLD QuickDrop**.

*(Tùy chọn tạo thủ công dự phòng: tạo Shortcut bật **Show in Share Sheet** → **Repeat with Each** → **Get Contents of URL** `POST http://dld-quickdrop.local:8765/api/v1/upload`, Header `Authorization: Bearer <your-device-token>`, Form File `file` = `Repeat Item`.)*

### Cách 2: Dùng Safari Web App (Không cần cài app)
- Mở Safari trên iPhone vào `http://dld-quickdrop.local:8765/`.
- Chọn tab **Send to PC**, chọn chế độ **Original Quality** hoặc **Optimized HD**, chọn nhiều ảnh/file rồi bấm **Send to PC**.
- Có thể bấm nút **Chia sẻ** của Safari → **Add to Home Screen (Thêm vào MH chính)** để dùng như ứng dụng độc lập.

---

## 5. Gửi file từ Windows PC → iPhone

1. Trên ứng dụng Windows, mở tab **Send to iPhone**.
2. Chọn thiết bị iPhone đích ở mục **Target iPhone** và chọn chất lượng ảnh (**Original** hoặc **Optimized HD**).
3. Kéo thả file/ảnh vào khung Dropzone hoặc bấm **Select Files...** để chọn nhiều file cùng lúc → bấm **Send to iPhone**.

### Cách 1 (Khuyên dùng): Phím tắt 1 chạm **"Receive from PC"** (Lưu thẳng vào Apple Photos)
Khi gọi endpoint `/api/v1/outbound/shortcut/pull` bằng token hợp lệ, hệ thống tự động coi đó là xác nhận của chủ iPhone, duyệt toàn bộ file đang chờ sang trạng thái sẵn sàng tải và chuyển thành `Completed` ngay khi tải xong:

1. Tạo một Shortcut mới tên **Receive from PC**.
2. Thêm **Get Contents of URL**:
   - **URL:** `http://dld-quickdrop.local:8765/api/v1/outbound/shortcut/pull`
   - **Method:** `POST` *(bắt buộc dùng `POST`, không dùng `GET`)*
   - **Headers:** Key = `Authorization`, Value = `Bearer <your-device-token>`
3. Thêm **Get Dictionary Value (Lấy giá trị từ từ điển)**:
   - **Get:** `Value`, **Key:** `files`, **in:** *Contents of URL*
4. Thêm **Repeat with Each** với đầu vào là *Dictionary Value* (mảng `files`):
   - Bên trong vòng lặp, thêm **Get Dictionary Value**: **Key:** `download_url`, **in:** *Repeat Item*
   - Thêm **Get Contents of URL**: **URL:** *Dictionary Value* (kết quả `download_url`), **Method:** `GET` *(không cần gắn thêm Header `Authorization` vì URL đã chứa sẵn `?dl_token=...`)*
   - Thêm **Save to Photo Album** (*Contents of URL*) để lưu ảnh/video thẳng vào thư viện Ảnh *(hoặc dùng **Save File** nếu nhận PDF/tài liệu/ZIP)*.
5. Ghim phím tắt **Receive from PC** ra Màn hình chính, Màn hình khóa, hoặc gán vào **Chạm mặt sau (Back Tap)**.

### Cách 2: Tải qua Safari Web App
- Mở Safari vào `http://dld-quickdrop.local:8765/` → tab **Receive from PC** (hoặc quét nhanh mã QR hiện lên ở banner *Ready on iPhone* trên PC).
- Bấm **Accept & Download** để tải về máy.

---

## 6. Cài đặt Thông báo đẩy tức thì (`ntfy` + iOS Automation)

Để iPhone rung / bật thông báo ngay khi bạn bấm **Send to iPhone** trên Windows:

1. **Trên Windows Dashboard → Settings → thẻ *iPhone Push Notifications (ntfy)*:**
   - Bấm **Generate Random Topic** để tạo một đường dẫn topic bí mật riêng (dạng `https://ntfy.sh/dld-quickdrop-<random_hex>`).
   - Tích chọn **Notify iPhone when sending files**.
   - Bấm **Save & Apply Settings**, sau đó bấm **Send Test** để thử.
2. **Trên iPhone:**
   - Cài ứng dụng miễn phí **ntfy** từ App Store và cho phép quyền Thông báo.
   - Mở **ntfy** → bấm dấu **+** → dán **Topic Name** (chỉ lấy phần tên sau `https://ntfy.sh/`, hoặc bấm nút **Copy Topic** trên Windows Settings).
3. **Trải nghiệm nhận file:**
   - Mỗi khi PC gửi file, iPhone sẽ nhận thông báo ưu tiên cao: **`DLD QuickDrop` — `PC muốn gửi X file (Y MB) cho bạn.`**
   - Bạn chỉ cần chạm vào phím tắt **Receive from PC** (trên Lock Screen Widget / Back Tap / Action Button) hoặc mở Safari để tải toàn bộ file về iPhone.

---

## 7. Quản lý Lịch sử, Thiết bị & Bảo mật

| Tab trên Windows | Chức năng chính |
| :--- | :--- |
| **Dashboard** | Bật/tắt Receiver, đổi nhanh thư mục ảnh, chọn chất lượng mặc định, mã QR ghép nối, thống kê trong ngày. |
| **Send to iPhone** | Gửi file sang iPhone, xem tiến độ truyền trực tiếp, hủy file đang chờ (`Cancel`). |
| **Transfers** | Xem toàn bộ lịch sử truyền 2 chiều (`iPhone → PC` và `PC → iPhone`), lọc theo chiều/loại/trạng thái, xem dung lượng tiết kiệm từ nén HD, xóa file an toàn. |
| **Devices** | Xem danh sách iPhone đã ghép nối; tạm ngắt (`Disconnect`), kết nối lại (`Reconnect`) hoặc thu hồi quyền (`Revoke`). |
| **Settings** | Thư mục lưu, cổng lắng nghe (`8765`), card mạng dự phòng, thông số nén HD, mDNS `.local`, tự khởi động cùng Windows, Firewall, Push Notification (`ntfy`) và dọn file tạm. |

**Bảo mật tích hợp sẵn:**
- Mọi token thiết bị đều được băm bằng `SHA-256` trước khi lưu xuống SQLite; không bao giờ ghi raw token hay secret topic ra file log.
- Chặn các định dạng thực thi nguy hiểm (`.exe`, `.msi`, `.bat`, `.cmd`, `.ps1`, `.vbs`, `.dll`...) ở cả hai chiều gửi/nhận.
- Giới hạn tần suất thử mã ghép nối để chống dò mã QR.

---

## 8. Khắc phục lỗi thường gặp (FAQ)

- **Gọi `/api/v1/outbound/shortcut/pull` báo lỗi `{"detail":"Method Not Allowed"}`:**
  - Endpoint này chỉ hỗ trợ phương thức **`POST`**. Hãy kiểm tra trong Apple Shortcut xem action *Get Contents of URL* đã đặt Method thành **`POST`** hay chưa.
- **iPhone không mở được `http://dld-quickdrop.local:8765`:**
  - Kiểm tra iPhone và PC có đang dùng cùng 1 mạng Wi-Fi (không bật VPN/4G trên iPhone).
  - Trên Windows → **Settings**, bấm **Configure LAN Firewall** và đảm bảo hồ sơ mạng Wi-Fi trên Windows đang là **Private**.
  - Nếu router chặn multicast mDNS, hãy sử dụng địa chỉ **Fallback IP** (`http://<IP-LAN-cua-PC>:8765`) hiển thị ngay trên **Dashboard**.
- **Shortcut báo không có file đang chờ dù đã bấm Send to iPhone:**
  - Kiểm tra lại mục **Target iPhone** lúc gửi đã chọn đúng thiết bị chưa, và phiên gửi chưa quá thời gian chờ 30 phút.
- **Không nhận được thông báo đẩy `ntfy`:**
  - Kiểm tra nút **Notify iPhone when sending files** đã bật và đã bấm **Save & Apply Settings**.
  - Bấm **Send Test** trong **Settings** để kiểm tra kết nối Internet từ PC tới `ntfy.sh`, đồng thời kiểm tra **Topic Name** trên app `ntfy` iPhone khớp hoàn toàn với trên Windows.
