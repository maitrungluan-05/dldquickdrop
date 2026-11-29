(function () {
  const STORAGE_KEY = "dld_quickdrop_lang";

  const TRANSLATIONS = {
    en: {
      // Shared topbar
      "lang.badge.vi": "🇻🇳 VI",
      "lang.badge.en": "🇺🇸 EN",
      "lang.switch_to_vi": "Switch to Tiếng Việt",
      "lang.switch_to_en": "Switch to English",
      "common.copy": "Copy",
      "common.copied": "Copied",
      "common.show": "Show",
      "common.hide": "Hide",
      "common.cancel": "Cancel",
      "common.refresh": "Refresh",
      "common.copy_failed_manual": "Copy failed in browser — select the text manually to copy.",

      // setup.html (/pair / /setup)
      "setup.page_title": "DLD QuickDrop — Pair iPhone",
      "setup.subtitle": "Zero-Config 1-Tap Setup",
      "setup.nav.uploader": "Web Uploader",
      "setup.claim.title": "Pair This iPhone",
      "setup.claim.desc": "Confirm your iPhone name to finish pairing with your Windows PC.",
      "setup.claim.code_label": "Pairing Code",
      "setup.claim.code_ph": "Enter or scan QR code from PC",
      "setup.claim.name_label": "Device Name",
      "setup.claim.name_ph": "e.g., My iPhone",
      "setup.claim.btn": "Complete Pairing",
      "setup.claim.pairing": "Pairing...",
      "setup.claim.waiting_approval": "Connecting... If prompted on your Windows PC, click Accept to approve this device.",
      "setup.claim.err_no_code": "Enter or scan the pairing QR code from your Windows PC.",
      "setup.claim.success": "Paired with {server_name}!",
      "setup.claim.existing": "Connected to {server_name} ({device_name}).",

      "setup.paired.title": "✅ Connected Successfully!",
      "setup.paired.mdns_active": "Zero-Config mDNS enabled ({host}) — stays connected even when PC Wi-Fi IP changes.",
      "setup.paired.mdns_fallback": "Linked with {url} — token saved automatically for Web Uploader.",
      "setup.step1.badge": "Step 1",
      "setup.step1.title": "Install Both Apple Shortcuts (First-Time Only)",
      "setup.step1.desc": "Tap the 2 buttons below to add the official Shortcuts from iCloud to your Apple Shortcuts app:",
      "setup.step1.send_btn": "📲 1. Install \"DLD QuickDrop\" (iPhone → PC)",
      "setup.step1.receive_btn": "📲 2. Install \"Nhận DLD QuickDrop\" (PC → iPhone)",

      "setup.step2.badge": "Step 2",
      "setup.step2.title": "Auto-Save Connection to iPhone (1-Tap)",
      "setup.step2.desc": "Tap below so the Shortcut fetches <code>config.json</code> directly from your PC and saves it to <code>iCloud Drive/Shortcuts/DLDQuickDrop/config.json</code> (no <code>.txt</code> rename issues or manual file moving):",
      "setup.step2.auto_btn": "⚡ Auto-Save Connection to iPhone",
      "setup.step2.download_btn": "📥 Download config.json manually",
      "setup.step2.copy_token_btn": "Copy Token",
      "setup.step2.copied_token": "✓ Token Copied!",
      "setup.step2.copy_token_fail": "Cannot auto-copy — expand Technical Details below to copy manually.",

      "setup.step3.badge": "Step 3",
      "setup.step3.title": "Start Sending & Receiving Immediately",
      "setup.step3.item1": "Select photos, videos, or documents on iPhone → tap <strong>Share</strong> → choose <strong>DLD QuickDrop</strong> to send to PC.",
      "setup.step3.item2": "Or run <strong>Nhận DLD QuickDrop</strong> to save files sent from PC straight into your Photos library.",

      "setup.push.label": "🔔 ntfy Push Notification Topic Name (Alerts when PC sends files)",
      "setup.adv.summary": "Technical Details & Manual Copy (Fallback)",
      "setup.adv.upload": "1. Upload Endpoint (Primary Zero-Config .local)",
      "setup.adv.fallback": "Fallback LAN IP Endpoint (if router blocks .local)",
      "setup.adv.auth": "2. Device Authorization Header Value",
      "setup.adv.pull": "3. Receive from PC Shortcut URL",
      "setup.adv.raw": "4. Raw Stream URL (Optional for large 4K videos)",
      "setup.adv.copy_json": "Copy Pre-Configured Shortcut JSON",
      "setup.adv.copied_json": "Copied Config JSON",
      "setup.open_uploader": "Open Web Uploader Now",

      // index.html (Web Uploader / Receiver)
      "web.page_title": "DLD QuickDrop",
      "web.subtitle.connecting": "Connecting...",
      "web.subtitle.unpaired": "Scan QR code on Windows PC",
      "web.subtitle.pc": "PC: {server_name}",
      "web.subtitle.re_pair": "Re-pairing required",
      "web.subtitle.unreachable": "Windows Receiver unreachable",
      "web.status.checking": "Checking",
      "web.status.unpaired": "Unpaired",
      "web.status.connected": "Connected",
      "web.status.paused": "Paused",
      "web.status.revoked": "Revoked",
      "web.status.offline": "Offline",
      "web.nav.setup": "Setup",
      "web.err.unreachable": "Cannot reach Windows Receiver. Make sure PC and iPhone share the same Wi-Fi.",
      "web.alert.new_outbound": "New file(s) sent from Windows PC — tap Accept & Download.",

      "web.pair.title": "Device Not Paired",
      "web.pair.desc": "Scan the QR code on your Windows PC camera, or paste a pairing code below.",
      "web.pair.code_label": "Pairing Code",
      "web.pair.code_ph": "Paste pairing code",
      "web.pair.name_label": "Device Name",
      "web.pair.name_default": "iPhone Safari",
      "web.pair.btn": "Pair Device",
      "web.pair.err_no_code": "Please enter a pairing code.",

      "web.tabs.send": "Send to PC",
      "web.tabs.receive": "Receive from PC",

      "web.send.title": "Send Photos, Videos & Files",
      "web.send.badge": "Paired as {device} · Max {max}",
      "web.send.badge_unlimited": "Unlimited",
      "web.send.badge_mb": "{mb} MB/file",
      "web.send.unpair": "Unpair",
      "web.quality.orig_title": "Original Quality",
      "web.quality.orig_sub": "Exact file, zero compression",
      "web.quality.opt_title": "Optimized HD (Save MB)",
      "web.quality.opt_sub": "Smart ~65-75% photo reduction",
      "web.drop.title": "Tap to Select Photos, Videos, or Files",
      "web.drop.sub": "Multi-select supported · Videos & documents stay untouched",
      "web.sel.summary": "{count} item(s) · {size}",
      "web.sel.clear": "Clear",
      "web.sel.send": "Send to PC",

      "web.queue.title": "Upload Queue",
      "web.queue.retry": "Retry Failed",
      "web.queue.queued": "Queued · {size}",
      "web.queue.uploading": "Uploading {pct}%{speed} · {size}",
      "web.queue.saved_opt": "Saved ({storedAs}) · {orig} → {final} (-{pct}%)",
      "web.queue.saved_orig": "Saved ({storedAs}) · {size}",
      "web.queue.saved_fallback": "Saved ({name})",
      "web.queue.failed": "Failed: {err}",
      "web.queue.unknown_err": "Unknown error",

      "web.receive.title": "Receive from Windows PC",
      "web.receive.sub": "Approve incoming files before downloading",
      "web.receive.empty": "No incoming transfers from Windows yet. Select files on your PC under \"Send to iPhone\".",
      "web.receive.tip_html": "<strong>Saving Photos &amp; Videos to iOS Photos:</strong> Safari saves downloads to the <em>Files</em> app (Downloads) or opens them via the Share Sheet. Tap <strong>Save / Share</strong> on a downloaded photo/video (or open it from Safari Downloads → Share) and choose <strong>Save Image</strong> / <strong>Save Video</strong>.",
      "web.receive.card_title": "From {source} · {count} file(s)",
      "web.receive.sub_opt_saved": "Optimized HD · {orig} → {final} (Saved {saved})",
      "web.receive.sub_mode": "{mode} · {size}",
      "web.receive.downloading": "{size} · Downloading {pct}%",
      "web.receive.downloaded": "{size} · Downloaded",
      "web.receive.error": "Error: {err}",
      "web.receive.cat_size": "{cat} · {size}",
      "web.receive.resave": "Re-save",
      "web.receive.download": "Download",
      "web.receive.save_photos": "Save to Photos",
      "web.receive.accept_all": "Accept & Download All ({count})",
      "web.receive.accept_one": "Accept & Download",
      "web.receive.downloading_btn": "Downloading...",
      "web.receive.decline": "Decline",
      "web.receive.download_all": "Download All Files",
      "api.err.request_failed": "Request failed ({status})",
      "api.err.upload_failed": "Upload failed ({status})",
      "api.err.network_lost": "Network connection lost while uploading. Check Wi-Fi and Windows Receiver.",
      "api.err.upload_cancelled": "Upload cancelled.",
      "api.err.download_failed": "Download failed ({status})"
    },
    vi: {
      // Shared topbar
      "lang.badge.vi": "🇻🇳 VI",
      "lang.badge.en": "🇺🇸 EN",
      "lang.switch_to_vi": "Chuyển sang Tiếng Việt",
      "lang.switch_to_en": "Chuyển sang Tiếng Anh (English)",
      "common.copy": "Copy",
      "common.copied": "Đã copy",
      "common.show": "Hiện",
      "common.hide": "Ẩn",
      "common.cancel": "Hủy",
      "common.refresh": "Làm mới",
      "common.copy_failed_manual": "Trình duyệt chặn copy tự động — vui lòng bôi đen văn bản để copy.",

      // setup.html (/pair / /setup)
      "setup.page_title": "DLD QuickDrop — Ghép nối iPhone",
      "setup.subtitle": "Cài đặt Zero-Config 1 chạm",
      "setup.nav.uploader": "Web Gửi/Nhận",
      "setup.claim.title": "Ghép nối iPhone này",
      "setup.claim.desc": "Xác nhận tên iPhone để hoàn tất ghép nối với máy tính Windows.",
      "setup.claim.code_label": "Mã ghép nối (Pairing Code)",
      "setup.claim.code_ph": "Nhập hoặc quét mã QR từ PC",
      "setup.claim.name_label": "Tên thiết bị",
      "setup.claim.name_ph": "VD: iPhone của tôi",
      "setup.claim.btn": "Hoàn tất ghép nối",
      "setup.claim.pairing": "Đang ghép nối...",
      "setup.claim.waiting_approval": "Đang kết nối... Nếu máy tính Windows hiện hộp thoại xác nhận, hãy bấm Chấp nhận.",
      "setup.claim.err_no_code": "Vui lòng nhập hoặc quét mã QR ghép nối từ máy tính Windows.",
      "setup.claim.success": "Đã ghép nối với {server_name}!",
      "setup.claim.existing": "Đã kết nối với {server_name} ({device_name}).",

      "setup.paired.title": "✅ Kết nối thành công!",
      "setup.paired.mdns_active": "Zero-Config mDNS đang bật ({host}) — tự giữ kết nối khi PC đổi IP Wi-Fi.",
      "setup.paired.mdns_fallback": "Đã liên kết với {url} — token đã lưu sẵn cho Web Gửi/Nhận.",
      "setup.step1.badge": "Bước 1",
      "setup.step1.title": "Cài đặt 2 Phím tắt vào iPhone (chỉ làm 1 lần đầu)",
      "setup.step1.desc": "Bấm lần lượt 2 nút bên dưới để thêm sẵn Phím tắt chính thức từ iCloud vào ứng dụng Phím tắt (Shortcuts):",
      "setup.step1.send_btn": "📲 1. Cài \"DLD QuickDrop\" (Gửi iPhone → PC)",
      "setup.step1.receive_btn": "📲 2. Cài \"Nhận DLD QuickDrop\" (Nhận PC → iPhone)",

      "setup.step2.badge": "Bước 2",
      "setup.step2.title": "Tự động lưu kết nối vào iPhone (1 chạm)",
      "setup.step2.desc": "Bấm nút dưới đây để Phím tắt tự tải trực tiếp file <code>config.json</code> chuẩn từ PC và lưu vào <code>iCloud Drive/Shortcuts/DLDQuickDrop/config.json</code> (không bị đổi thành <code>.txt</code> và không cần di chuyển thủ công):",
      "setup.step2.auto_btn": "⚡ Tự động lưu kết nối vào iPhone",
      "setup.step2.download_btn": "📥 Tải thủ công config.json",
      "setup.step2.copy_token_btn": "Copy Token",
      "setup.step2.copied_token": "✓ Đã copy Token!",
      "setup.step2.copy_token_fail": "Không thể copy tự động — mở mục Chi tiết kỹ thuật bên dưới để copy.",

      "setup.step3.badge": "Bước 3",
      "setup.step3.title": "Bắt đầu gửi & nhận ngay",
      "setup.step3.item1": "Chọn nhiều ảnh, video hoặc tài liệu trên iPhone → bấm <strong>Chia sẻ (Share)</strong> → chọn <strong>DLD QuickDrop</strong> để gửi sang PC.",
      "setup.step3.item2": "Hoặc chạy <strong>Nhận DLD QuickDrop</strong> để tải file từ PC thẳng vào thư viện Ảnh.",

      "setup.push.label": "🔔 Tên Topic Thông báo đẩy ntfy (Báo cho iPhone khi PC gửi file)",
      "setup.adv.summary": "Chi tiết kỹ thuật & Copy thủ công (Dự phòng)",
      "setup.adv.upload": "1. Đường dẫn Tải lên (Zero-Config .local)",
      "setup.adv.fallback": "Đường dẫn IP LAN dự phòng (nếu router chặn .local)",
      "setup.adv.auth": "2. Mã xác thực Device Authorization Header",
      "setup.adv.pull": "3. Đường dẫn Phím tắt Nhận từ PC",
      "setup.adv.raw": "4. Đường dẫn Raw Stream (Cho Video 4K lớn)",
      "setup.adv.copy_json": "Copy cấu hình JSON đầy đủ",
      "setup.adv.copied_json": "Đã copy JSON cấu hình",
      "setup.open_uploader": "Mở Web Gửi/Nhận Ngay",

      // index.html (Web Uploader / Receiver)
      "web.page_title": "DLD QuickDrop",
      "web.subtitle.connecting": "Đang kết nối...",
      "web.subtitle.unpaired": "Quét mã QR trên máy tính Windows",
      "web.subtitle.pc": "PC: {server_name}",
      "web.subtitle.re_pair": "Cần ghép nối lại",
      "web.subtitle.unreachable": "Không kết nối được tới máy Windows",
      "web.status.checking": "Đang kiểm tra",
      "web.status.unpaired": "Chưa ghép",
      "web.status.connected": "Đã kết nối",
      "web.status.paused": "Tạm dừng",
      "web.status.revoked": "Đã thu hồi",
      "web.status.offline": "Mất kết nối",
      "web.nav.setup": "Cài đặt",
      "web.err.unreachable": "Không thể kết nối tới ứng dụng Windows. Hãy kiểm tra PC và iPhone dùng chung Wi-Fi.",
      "web.alert.new_outbound": "Có tệp mới gửi từ Windows PC — bấm Nhận & Tải về.",

      "web.pair.title": "Thiết bị chưa ghép nối",
      "web.pair.desc": "Dùng Camera iPhone quét mã QR trên màn hình Windows, hoặc dán mã ghép nối bên dưới.",
      "web.pair.code_label": "Mã ghép nối (Pairing Code)",
      "web.pair.code_ph": "Dán mã ghép nối",
      "web.pair.name_label": "Tên thiết bị",
      "web.pair.name_default": "iPhone Safari",
      "web.pair.btn": "Ghép nối thiết bị",
      "web.pair.err_no_code": "Vui lòng nhập mã ghép nối.",

      "web.tabs.send": "Gửi sang PC",
      "web.tabs.receive": "Nhận từ PC",

      "web.send.title": "Gửi Ảnh, Video & Tệp",
      "web.send.badge": "Đã ghép: {device} · Tối đa {max}",
      "web.send.badge_unlimited": "Không giới hạn",
      "web.send.badge_mb": "{mb} MB/tệp",
      "web.send.unpair": "Hủy ghép",
      "web.quality.orig_title": "Chất lượng gốc",
      "web.quality.orig_sub": "Giữ nguyên dung lượng, không nén",
      "web.quality.opt_title": "Tối ưu HD (Tiết kiệm MB)",
      "web.quality.opt_sub": "Giảm thông minh ~65–75% dung lượng ảnh",
      "web.drop.title": "Chạm để chọn Ảnh, Video hoặc Tệp",
      "web.drop.sub": "Hỗ trợ chọn nhiều tệp · Video & tài liệu được giữ nguyên gốc",
      "web.sel.summary": "{count} tệp · {size}",
      "web.sel.clear": "Xóa chọn",
      "web.sel.send": "Gửi sang PC",

      "web.queue.title": "Hàng đợi tải lên",
      "web.queue.retry": "Thử lại tệp lỗi",
      "web.queue.queued": "Đang chờ · {size}",
      "web.queue.uploading": "Đang tải {pct}%{speed} · {size}",
      "web.queue.saved_opt": "Đã lưu ({storedAs}) · {orig} → {final} (-{pct}%)",
      "web.queue.saved_orig": "Đã lưu ({storedAs}) · {size}",
      "web.queue.saved_fallback": "Đã lưu ({name})",
      "web.queue.failed": "Lỗi: {err}",
      "web.queue.unknown_err": "Lỗi không xác định",

      "web.receive.title": "Nhận tệp từ Windows PC",
      "web.receive.sub": "Xác nhận tệp gửi đến trước khi tải về",
      "web.receive.empty": "Chưa có tệp nào gửi từ Windows. Hãy chọn tệp ở tab \"Gửi sang iPhone\" trên PC.",
      "web.receive.tip_html": "<strong>Lưu Ảnh &amp; Video vào Thư viện Ảnh iPhone:</strong> Safari mặc định lưu tải về vào ứng dụng <em>Tệp (Files)</em>. Hãy chạm <strong>Lưu vào Ảnh (Save / Share)</strong> bên dưới (hoặc mở trong Tải về của Safari → Chia sẻ) và chọn <strong>Lưu hình ảnh / Lưu video</strong>.",
      "web.receive.card_title": "Từ {source} · {count} tệp",
      "web.receive.sub_opt_saved": "Tối ưu HD · {orig} → {final} (Giảm {saved})",
      "web.receive.sub_mode": "{mode} · {size}",
      "web.receive.downloading": "{size} · Đang tải {pct}%",
      "web.receive.downloaded": "{size} · Đã tải xong",
      "web.receive.error": "Lỗi: {err}",
      "web.receive.cat_size": "{cat} · {size}",
      "web.receive.resave": "Lưu lại",
      "web.receive.download": "Tải về",
      "web.receive.save_photos": "Lưu vào Ảnh",
      "web.receive.accept_all": "Nhận & Tải tất cả ({count})",
      "web.receive.accept_one": "Nhận & Tải về",
      "web.receive.downloading_btn": "Đang tải...",
      "web.receive.decline": "Từ chối",
      "web.receive.download_all": "Tải toàn bộ tệp",
      "api.err.request_failed": "Yêu cầu thất bại ({status})",
      "api.err.upload_failed": "Tải lên thất bại ({status})",
      "api.err.network_lost": "Mất kết nối mạng khi đang tải lên. Vui lòng kiểm tra Wi-Fi và ứng dụng Windows.",
      "api.err.upload_cancelled": "Đã hủy tải lên.",
      "api.err.download_failed": "Tải về thất bại ({status})"
    }
  };

  function normalizeLang(val) {
    if (!val || typeof val !== "string") return "en";
    const lower = val.trim().toLowerCase().replace("_", "-");
    return lower.startsWith("vi") ? "vi" : "en";
  }

  function detectInitialLang() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "vi" || saved === "en") return saved;
    } catch (_e) {}
    const browserLang = (navigator.language || navigator.userLanguage || "en").toLowerCase();
    return browserLang.startsWith("vi") ? "vi" : "en";
  }

  let currentLang = detectInitialLang();
  const listeners = new Set();

  function t(key, vars) {
    const dict = TRANSLATIONS[currentLang] || TRANSLATIONS.en;
    let text = dict[key] !== undefined ? dict[key] : (TRANSLATIONS.en[key] !== undefined ? TRANSLATIONS.en[key] : key);
    if (vars && typeof vars === "object") {
      Object.keys(vars).forEach((k) => {
        text = text.replaceAll(`{${k}}`, String(vars[k]));
      });
    }
    return text;
  }

  function applyDom(root) {
    const scope = root || document;
    document.documentElement.lang = currentLang;

    const pageTitleKey = document.documentElement.dataset.i18nTitle;
    if (pageTitleKey) {
      document.title = t(pageTitleKey);
    }

    scope.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    scope.querySelectorAll("[data-i18n-html]").forEach((el) => {
      el.innerHTML = t(el.dataset.i18nHtml);
    });
    scope.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", t(el.dataset.i18nPlaceholder));
    });

    const toggleBtn = document.getElementById("lang-toggle-btn");
    if (toggleBtn) {
      toggleBtn.textContent = currentLang === "vi" ? t("lang.badge.vi") : t("lang.badge.en");
      toggleBtn.dataset.lang = currentLang;
      toggleBtn.title = currentLang === "vi" ? t("lang.switch_to_en") : t("lang.switch_to_vi");
      toggleBtn.setAttribute("aria-label", toggleBtn.title);
    }
  }

  function setLang(lang) {
    const next = normalizeLang(lang);
    currentLang = next;
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch (_e) {}
    applyDom(document);
    listeners.forEach((fn) => {
      try {
        fn(next);
      } catch (_e) {}
    });
  }

  function toggle() {
    setLang(currentLang === "vi" ? "en" : "vi");
  }

  function initToggleButton() {
    const toggleBtn = document.getElementById("lang-toggle-btn");
    if (toggleBtn && !toggleBtn.dataset.i18nWired) {
      toggleBtn.dataset.i18nWired = "1";
      toggleBtn.addEventListener("click", toggle);
    }
    applyDom(document);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initToggleButton);
  } else {
    initToggleButton();
  }

  window.QuickDropI18n = {
    STORAGE_KEY,
    getLang: () => currentLang,
    setLang,
    toggle,
    t,
    applyDom,
    onChange: (fn) => {
      if (typeof fn === "function") listeners.add(fn);
    }
  };
})();
