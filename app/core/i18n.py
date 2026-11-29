from __future__ import annotations

import ctypes
import locale
import sys
from typing import Any

SUPPORTED_LANGUAGES = ("vi", "en")


def normalize_language(value: str | None, default: str = "en") -> str:
    """Normalize a language tag or code into 'vi' or 'en'."""
    if not value:
        return default if default in SUPPORTED_LANGUAGES else "en"
    lowered = value.strip().lower().replace("_", "-")
    if lowered.startswith("vi") or "vietnam" in lowered:
        return "vi"
    if lowered.startswith("en"):
        return "en"
    return default if default in SUPPORTED_LANGUAGES else "en"


def detect_system_language() -> str:
    """Detect initial UI language from OS UI settings ('vi' for Vietnamese, else 'en')."""
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            # Primary language ID 0x2A = Vietnamese (0x042A)
            if (int(lang_id) & 0x3FF) == 0x2A:
                return "vi"
        except Exception:
            pass

    try:
        loc = locale.getlocale()[0]
        if loc and (loc.lower().startswith("vi") or "vietnam" in loc.lower()):
            return "vi"
    except Exception:
        pass

    return "en"


TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Navigation & Header
        "app.title": "DLD QuickDrop — Windows ↔ iPhone LAN Bridge",
        "app.brand_sub": "Local-First Bridge",
        "app.version": "v2.0.0 · Two-Way LAN",
        "nav.dashboard": "Dashboard",
        "nav.send": "Send to iPhone",
        "nav.transfers": "Transfers",
        "nav.devices": "Devices",
        "nav.settings": "Settings",
        "nav.donate": "☕ Buy me a coffee",
        "lang.badge.vi": "🇻🇳 VI",
        "lang.badge.en": "🇺🇸 EN",
        "lang.tooltip.to_vi": "Switch language to Tiếng Việt",
        "lang.tooltip.to_en": "Switch language to English",
        "toolbar.server_start": "Start Server",
        "toolbar.server_stop": "Stop Server",
        "toolbar.open_folder": "Open Folder",
        "toolbar.cafe_off": "Public Wi-Fi: Normal",
        "toolbar.cafe_on": "Cafe Mode: ON",
        "status.server_online": "Server: Online ({ip}:{port})",
        "status.server_offline": "Server: Offline",
        "status.url_pane": "LAN URL: {url}",
        "status.devices_ratio": "Devices: {connected}/{max_dev}",
        "status.mode_standard": "Mode: Standard LAN",
        "status.mode_cafe": "Mode: Cafe (Max 1 · Temp)",

        # Pairing Approval Dialog
        "pair.approval.title": "Device Pairing Request",
        "pair.approval.body": (
            "A device is requesting to pair with this Windows PC:\n\n"
            "  • Device Name: {name}\n"
            "  • Device Type: {dtype}\n"
            "  • LAN IP: {ip}\n\n"
            "Do you want to accept this connection?"
        ),
        "pair.approval.accept": "Accept",
        "pair.approval.reject": "Reject",

        # System Tray
        "tray.tooltip": "DLD QuickDrop",
        "tray.status.starting": "Receiver: Starting...",
        "tray.status.running": "Online — {ip}:{port}",
        "tray.status.stopped": "Receiver: Offline",
        "tray.tooltip.running": "DLD QuickDrop (Online: {ip}:{port})",
        "tray.tooltip.stopped": "DLD QuickDrop (Offline)",
        "tray.open": "Open Dashboard",
        "tray.open_folder": "Open Received Folder",
        "tray.stop_server": "Stop Receiver",
        "tray.start_server": "Start Receiver",
        "tray.switch_lang": "Language: 🇻🇳 VI / 🇺🇸 EN",
        "tray.quit": "Quit DLD QuickDrop",

        # Notifications
        "notif.complete.title": "DLD QuickDrop — Transfer Complete",
        "notif.complete.body": "Received {count} {noun} ({size}) from {device}. Click to open folder.",
        "notif.noun.one": "file",
        "notif.noun.many": "files",

        # Common
        "common.browse": "Browse",
        "common.open": "Open",
        "common.reset": "Reset",
        "common.copy": "Copy",
        "common.show": "Show",
        "common.hide": "Hide",
        "common.refresh": "Refresh",
        "common.close": "Close",
        "common.cancel": "Cancel",
        "common.delete": "Delete",
        "common.remove": "Remove",

        # Donate Card / Dialog
        "donate.title": "☕ Buy me a coffee",
        "donate.card_title": "☕ Buy me a coffee",
        "donate.bank_label": "Bank:",
        "donate.acc_num_label": "Account No.:",
        "donate.acc_name_label": "Account Holder:",
        "donate.note_label": "Transfer Note:",
        "donate.copy_acc": "Copy Acc. No.",
        "donate.copy_note": "Copy Note",
        "donate.copied_acc": "✓ Copied!",
        "donate.copied_note": "✓ Copied note!",
        "donate.popup_acc": "Account number copied!",
        "donate.popup_note": "Transfer note copied!",
        "donate.caption": "If DLD QuickDrop helps your workflow, consider buying the author a coffee ☕",

        # Dashboard View
        "dash.status.online_pill": "Receiver Online",
        "dash.status.offline_pill": "Receiver Offline",
        "dash.status.endpoint": "{base_url}  ·  Fallback IP: {ip}:{port}  ({mdns_tag})",
        "dash.status.mdns_active": "mDNS: {host}",
        "dash.status.mdns_ip": "IP Mode",
        "dash.status.copy_url": "Copy URL",
        "dash.status.copied_url": "Copied!",
        "dash.status.start_btn": "Start Receiver",
        "dash.status.stop_btn": "Stop Receiver",
        "dash.folder.title": "Photos Save Folder",
        "dash.folder.choose_btn": "Choose Photos Folder",
        "dash.folder.open_btn": "Open Folder",
        "dash.folder.dialog_title": "Choose Folder for Saving Photos",
        "dash.folder.err_title": "Folder Error",
        "dash.folder.err_body": "Cannot use folder:\n{exc}",
        "dash.quality.title": "Default Transfer Quality (Shortcuts & Transfers)",
        "dash.quality.sub": "Original preserves exact bytes; Optimized HD reduces large photos ~65–75%.",
        "dash.quality.original": "Original Quality",
        "dash.quality.optimized": "Optimized HD (Save MB)",
        "dash.kpi.devices": "Connected Devices",
        "dash.kpi.today": "Files Received Today",
        "dash.kpi.storage": "Total Storage Received",
        "dash.qr.title": "iPhone QR Pairing",
        "dash.qr.sub": "Scan with iPhone Camera → install 2 Shortcuts → 1 tap to auto-save connection.",
        "dash.qr.push_tip": "Tip: Enable ntfy Push Alerts in Settings to notify your iPhone when sending files.",
        "dash.qr.btn_new": "Generate New QR",
        "dash.qr.code_prefix": "Code: {code}",
        "dash.qr.none": "No active pairing QR",
        "dash.qr.used": "QR used (1-time) — click Generate New QR",
        "dash.qr.expired": "QR expired — click Generate New QR",
        "dash.qr.expires_dash": "Expires in —",
        "dash.qr.expires_in": "Expires in {mins:02d}:{secs:02d}",
        "dash.group.server": "Server Connection",
        "dash.group.storage": "Photos & Default Quality",
        "dash.group.stats": "Overview Metrics",
        "dash.group.qr": "One-Time QR Pairing",
        "dash.group.recent": "Recent Transfers",
        "dash.recent.title": "Recent Transfers",
        "dash.recent.col.file": "File",
        "dash.recent.col.cat": "Category",
        "dash.recent.col.size": "Size",
        "dash.recent.col.device": "Device",
        "dash.recent.col.time": "Time",

        # Send to iPhone View
        "send.top.title": "Send Files to iPhone",
        "send.top.device": "Target iPhone:",
        "send.top.refresh_dev": "Refresh Devices",
        "send.top.no_devices": "No connected paired iPhone (pair via QR first)",
        "send.top.quality": "Image Quality:",
        "send.top.q_orig": "Original (Full Quality)",
        "send.top.q_opt": "Optimized HD (Zalo-style, Save 65–75% MB)",
        "send.drop.title": "Drag & Drop Photos, Videos, or Files Here",
        "send.drop.sub": "Supports multi-file selection · Videos & documents are never altered",
        "send.drop.btn_files": "Select Files...",
        "send.drop.btn_clear": "Clear Selection",
        "send.drop.summary_empty": "No files selected",
        "send.drop.summary_count": "{count} file(s) · {size}",
        "send.drop.btn_send": "Send to iPhone",
        "send.drop.btn_preparing": "Preparing...",
        "send.staged.col.file": "File",
        "send.staged.col.cat": "Category",
        "send.staged.col.size": "Original Size",
        "send.staged.col.remove": "Remove",
        "send.ready.title_tpl": "Ready for {device} ({count} file(s))",
        "send.ready.title_idle": "Ready on iPhone",
        "send.ready.desc": (
            "1-Tap: Run your 'Nhận DLD QuickDrop' Shortcut (saves straight to Photos), "
            "tap 'Accept & Download' in Safari (auto-switches tab), or scan this QR with iPhone Camera."
        ),
        "send.outbound.title": "Outgoing Transfers (Windows → iPhone)",
        "send.outbound.col.dest": "Destination",
        "send.outbound.col.files": "Files",
        "send.outbound.col.quality": "Quality",
        "send.outbound.col.size": "Size (Orig → Sent)",
        "send.outbound.col.status": "Status",
        "send.outbound.col.action": "Action",
        "send.outbound.more": " (+{n} more)",
        "send.outbound.sending": "Sending {name}...",
        "send.outbound.progress": "Sending {name}: {sent} / {total} · {speed}",
        "send.msg.no_device_title": "No Target Device",
        "send.msg.no_device_body": "Pair and connect an iPhone first.",
        "send.msg.empty_title": "No Files Selected",
        "send.msg.empty_body": "Select or drop at least one file.",
        "send.msg.failed_title": "Send Failed",
        "send.msg.cancel_title": "Cancel Transfer",
        "send.msg.dialog_files": "Select Photos, Videos, or Files to Send to iPhone",

        # Transfers View
        "xfer.active.title": "Live Transfers",
        "xfer.active.empty": "No active transfers right now.",
        "xfer.active.starting": "{name} — starting...",
        "xfer.active.sending": "Sending",
        "xfer.active.receiving": "Receiving",
        "xfer.filter.search": "Search filename...",
        "xfer.filter.dir.all": "All Directions",
        "xfer.filter.dir.in": "iPhone → PC",
        "xfer.filter.dir.out": "PC → iPhone",
        "xfer.filter.cat.all": "All Categories",
        "xfer.filter.cat.photos": "Photos",
        "xfer.filter.cat.videos": "Videos",
        "xfer.filter.cat.files": "Files",
        "xfer.filter.status.all": "All Statuses",
        "xfer.filter.status.pending": "Pending",
        "xfer.filter.status.accepted": "Accepted",
        "xfer.filter.status.completed": "Completed",
        "xfer.filter.status.failed": "Failed",
        "xfer.filter.status.cancelled": "Cancelled",
        "xfer.filter.status.declined": "Declined",
        "xfer.table.col.file": "File",
        "xfer.table.col.dir": "Direction",
        "xfer.table.col.size": "Quality / Size",
        "xfer.table.col.speed": "Speed",
        "xfer.table.col.status": "Status",
        "xfer.table.col.device": "Device",
        "xfer.table.col.time": "Time",
        "xfer.table.col.type": "Type",
        "xfer.table.col.actions": "Actions",
        "xfer.btn.folder": "Folder",
        "xfer.msg.cancel_title": "Cancel Transfer",
        "xfer.confirm_delete.title": "Delete File",
        "xfer.confirm_delete.body": "Delete '{filename}' from disk and remove from history?",

        # Devices View
        "dev.title": "Paired Devices",
        "dev.sub": "Only paired devices with a valid token can upload files to this PC.",
        "dev.group.controls": "Device & Pairing Session Controls",
        "dev.group.list": "Paired Devices List",
        "dev.btn.revoke_qr": "Invalidate Active QR Codes",
        "dev.btn.dedup": "Remove Duplicates",
        "dev.btn.clear_all": "Clear All",
        "dev.table.col.name": "Device Name",
        "dev.table.col.type": "Type",
        "dev.table.col.ip": "Last IP",
        "dev.table.col.mode": "Session",
        "dev.table.col.status": "Status",
        "dev.table.col.last_seen": "Last Seen",
        "dev.table.col.actions": "Actions",
        "dev.mode.permanent": "Saved",
        "dev.mode.temporary": "Temp (Cafe)",
        "dev.status.connected": "Connected",
        "dev.status.disconnected": "Disconnected",
        "dev.status.revoked": "Revoked",
        "dev.btn.disconnect": "Disconnect",
        "dev.btn.reconnect": "Reconnect",
        "dev.btn.revoke": "Revoke",
        "dev.status.permanent": "Revoked",
        "dev.confirm_revoke.title": "Revoke Device",
        "dev.confirm_revoke.body": "Permanently revoke '{name}'? It will need to scan a new QR code to send files again.",
        "dev.msg.qr_revoked.title": "Pairing Sessions Cleared",
        "dev.msg.qr_revoked.body": "Invalidated {count} active pairing QR session(s).",
        "dev.msg.dedup.title": "Deduplicate Devices",
        "dev.msg.dedup.body": "Merged {groups} group(s) and removed {removed} duplicate device record(s).",
        "dev.msg.dedup.none": "No duplicate devices found.",
        "dev.confirm_clear.title": "Clear All Devices",
        "dev.confirm_clear.body": "Revoke all tokens and clear all paired devices from the list?",
        "dev.msg.clear.title": "Devices Cleared",
        "dev.msg.clear.body": "Revoked and cleared {count} device record(s).",

        # Settings View
        "set.sec.title": "Public Wi-Fi & Pairing Security",
        "set.sec.cafe_chk": "Cafe / Public Wi-Fi Mode (Max 1 device, 60s 1-time QR, approval popup, temp session)",
        "set.sec.cafe_hint": "Temporary Cafe Mode sessions are automatically revoked after 30 min idle or when DLD QuickDrop closes.",
        "set.sec.max_devices": "Max Paired Devices",
        "set.sec.approval_chk": "Require Windows approval dialog when a new device scans QR",
        "set.sec.idle_timeout": "Auto-Revoke Idle Devices",
        "set.sec.idle_disabled": "Disabled (Stay connected)",
        "set.sec.idle_suffix": " min",
        "set.net.title": "Receiver & Network Settings",
        "set.net.language": "Interface Language",
        "set.net.lang.vi": "🇻🇳 Tiếng Việt (Vietnamese)",
        "set.net.lang.en": "🇺🇸 English",
        "set.net.server_name": "PC Display Name",
        "set.net.mdns_host": "mDNS Local Hostname (.local)",
        "set.net.mdns_ph": "dld-quickdrop (advertises dld-quickdrop.local)",
        "set.net.save_dir": "Save Directory",
        "set.net.photos_dir": "Photos Folder (Optional)",
        "set.net.photos_ph": "Default: <Save Directory>\\Photos",
        "set.net.port": "Listening Port",
        "set.net.interface": "LAN Interface (Fallback IP)",
        "set.net.iface_auto": "Auto (Primary Active LAN IP)",
        "set.net.iface_primary": " (Primary)",
        "set.net.max_size": "Max File Size",
        "set.net.max_size_unlimited": "Unlimited (No Limit)",
        "set.net.concurrency": "Max Concurrent Uploads",
        "set.net.ttl": "One-Time QR Lifetime (sec)",
        "set.net.ttl_suffix": " s",
        "set.net.quality_default": "Default Image Quality",
        "set.net.quality.orig": "Original (Full Quality, Zero Compression)",
        "set.net.quality.opt": "Optimized HD (Zalo-style, Save 65–75% MB)",
        "set.net.max_edge": "Optimized Max Long-Edge",
        "set.net.jpeg_q": "Optimized Image Quality",
        "set.net.chk.mdns": "Enable Zero-Config mDNS (.local) discovery on LAN",
        "set.net.chk.autostart": "Auto-start DLD QuickDrop silently when Windows starts",
        "set.net.chk.minimized": "Start minimized in Windows System Tray",
        "set.net.chk.notif": "Show Windows notification when files arrive",
        "set.net.fw_checking": "Windows LAN Firewall: Checking...",
        "set.net.fw_allowed": "Windows LAN Firewall: Allowed for TCP port {port} (Private network).",
        "set.net.fw_missing": "Windows LAN Firewall: No rule detected for TCP port {port}.",
        "set.net.btn.firewall": "Configure LAN Firewall",
        "set.net.btn.save": "Save & Apply Settings",
        "set.net.dialog.save_dir": "Select Save Directory",
        "set.net.dialog.photos_dir": "Select Photos Folder",
        "set.push.title": "iPhone Push Notifications (ntfy)",
        "set.push.chk": "Notify iPhone when sending files",
        "set.push.topic": "Push Notification Topic URL",
        "set.push.placeholder": "https://ntfy.sh/dld-quickdrop-<random_secret_topic>",
        "set.push.btn.gen": "Generate Random Topic",
        "set.push.btn.copy": "Copy Topic",
        "set.push.btn.test": "Send Test",
        "set.push.btn.sending": "Sending...",
        "set.push.hint_none": "iPhone ntfy Topic Name: Not configured",
        "set.push.hint_set": "iPhone ntfy Topic Name to subscribe: {topic}",
        "set.push.guide": (
            "Setup Guide (ntfy + iOS Automation):\n"
            "1. Click 'Generate Random Topic' above (or paste your own ntfy/HTTP topic URL) and enable notifications.\n"
            "2. Install the free 'ntfy' app on iPhone (App Store), tap '+', and subscribe to the Topic Name shown above.\n"
            "3. Set up your 'Nhận DLD QuickDrop' Apple Shortcut (already installed during QR setup) and trigger it via Shortcuts, Lock Screen Widget, or iOS Automation whenever a high-priority 'DLD QuickDrop' alert arrives."
        ),
        "set.storage.title": "Storage Management",
        "set.storage.btn.clean": "Clean Incomplete Temp Files",
        "set.storage.btn.refresh": "Refresh Storage",
        "set.storage.summary": (
            "Base Location: {save_dir}\n"
            "Photos Location: {photos_dir}\n"
            "Photos: {p_cnt} files ({p_bytes})   ·   Videos: {v_cnt} files ({v_bytes})   ·   Files: {f_cnt} files ({f_bytes})\n"
            "Temporary (.incoming): {t_cnt} files ({t_bytes})   ·   Drive Free Space: {free_bytes}"
        ),
        "set.msg.fw_title": "Firewall Configuration",
        "set.msg.clean_title": "Cleanup Complete",
        "set.msg.clean_body": "Removed {removed} incomplete temporary file(s).",
        "set.msg.push_topic_title": "Push Topic",
        "set.msg.push_topic_empty": "Generate or enter a Push Notification Topic URL first.",
        "set.msg.push_copied_title": "Copied Topic Name",
        "set.msg.push_copied_body": "Copied '{topic}' to clipboard.\nPaste this Topic Name in the ntfy iOS app.",
        "set.msg.push_invalid_title": "Invalid Push Topic URL",
        "set.msg.push_missing_title": "Push Topic Missing",
        "set.msg.push_missing_body": "Click 'Generate Random Topic' or enter a Push Notification Topic URL first.",
        "set.msg.push_ok_title": "Push Test Succeeded",
        "set.msg.push_fail_title": "Push Test Failed",
        "set.msg.push_test_body": "DLD QuickDrop: Test push notification from Windows PC.",
        "set.msg.invalid_dir_title": "Invalid Directory",
        "set.msg.invalid_dir_body": "Save directory cannot be empty.",
        "set.msg.dir_err_title": "Directory Error",
        "set.msg.dir_err_body": "Cannot use directory:\n{exc}",
        "set.msg.pdir_err_title": "Photos Directory Error",
        "set.msg.pdir_err_body": "Cannot use photos folder:\n{exc}",
        "set.msg.autostart_warn_title": "Auto Start Warning",
        "set.msg.autostart_warn_body": "Settings saved, but Windows Auto Start registry update failed:\n{err}",
        "set.msg.saved_title": "Settings Saved",
        "set.msg.saved_body": "Settings have been applied.",

        # Categories & Status helpers
        "cat.photos": "Photos",
        "cat.photo": "Photo",
        "cat.videos": "Videos",
        "cat.video": "Video",
        "cat.files": "Files",
        "status.pending": "Pending",
        "status.accepted": "Accepted",
        "status.transferring": "Transferring",
        "status.completed": "Completed",
        "status.failed": "Failed",
        "status.cancelled": "Cancelled",
        "status.declined": "Declined",
        "status.expired": "Expired",
        "qual.original": "Original",
        "qual.optimized": "Optimized HD",
    },
    "vi": {
        # Navigation & Header
        "app.title": "DLD QuickDrop — Truyền file LAN 2 chiều (Windows ↔ iPhone)",
        "app.brand_sub": "Truyền LAN nội bộ",
        "app.version": "v2.0.0 · LAN 2 chiều",
        "nav.dashboard": "Tổng quan",
        "nav.send": "Gửi sang iPhone",
        "nav.transfers": "Lịch sử truyền",
        "nav.devices": "Thiết bị",
        "nav.settings": "Cài đặt",
        "nav.donate": "☕ Ủng hộ tác giả",
        "lang.badge.vi": "🇻🇳 VI",
        "lang.badge.en": "🇺🇸 EN",
        "lang.tooltip.to_vi": "Chuyển sang Tiếng Việt",
        "lang.tooltip.to_en": "Chuyển sang Tiếng Anh (English)",
        "toolbar.server_start": "Bật máy chủ",
        "toolbar.server_stop": "Dừng máy chủ",
        "toolbar.open_folder": "Mở thư mục",
        "toolbar.cafe_off": "Wi-Fi công cộng: Tắt",
        "toolbar.cafe_on": "Chế độ Quán cà phê: BẬT",
        "status.server_online": "Máy chủ: Đang chạy ({ip}:{port})",
        "status.server_offline": "Máy chủ: Đã dừng",
        "status.url_pane": "Địa chỉ LAN: {url}",
        "status.devices_ratio": "Thiết bị: {connected}/{max_dev}",
        "status.mode_standard": "Chế độ: LAN Tiêu chuẩn",
        "status.mode_cafe": "Chế độ: Quán cà phê (Tối đa 1 · Tạm thời)",

        # Pairing Approval Dialog
        "pair.approval.title": "Yêu cầu ghép nối thiết bị",
        "pair.approval.body": (
            "Có thiết bị đang muốn ghép nối với máy tính Windows này:\n\n"
            "  • Tên thiết bị: {name}\n"
            "  • Loại thiết bị: {dtype}\n"
            "  • Địa chỉ IP LAN: {ip}\n\n"
            "Bạn có muốn chấp nhận kết nối này không?"
        ),
        "pair.approval.accept": "Chấp nhận",
        "pair.approval.reject": "Từ chối",

        # System Tray
        "tray.tooltip": "DLD QuickDrop",
        "tray.status.starting": "Máy chủ: Đang khởi động...",
        "tray.status.running": "Đang chạy — {ip}:{port}",
        "tray.status.stopped": "Máy chủ: Đã dừng",
        "tray.tooltip.running": "DLD QuickDrop (Đang chạy: {ip}:{port})",
        "tray.tooltip.stopped": "DLD QuickDrop (Đã dừng)",
        "tray.open": "Mở Bảng điều khiển",
        "tray.open_folder": "Mở thư mục lưu tệp",
        "tray.stop_server": "Dừng máy chủ",
        "tray.start_server": "Bật máy chủ",
        "tray.switch_lang": "Ngôn ngữ: 🇻🇳 VI / 🇺🇸 EN",
        "tray.quit": "Thoát DLD QuickDrop",

        # Notifications
        "notif.complete.title": "DLD QuickDrop — Truyền tải hoàn tất",
        "notif.complete.body": "Đã nhận {count} {noun} ({size}) từ {device}. Bấm để mở thư mục.",
        "notif.noun.one": "tệp",
        "notif.noun.many": "tệp",

        # Common
        "common.browse": "Chọn",
        "common.open": "Mở",
        "common.reset": "Mặc định",
        "common.copy": "Copy",
        "common.show": "Hiện",
        "common.hide": "Ẩn",
        "common.refresh": "Làm mới",
        "common.close": "Đóng",
        "common.cancel": "Hủy",
        "common.delete": "Xóa",
        "common.remove": "Xóa",

        # Donate Card / Dialog
        "donate.title": "☕ Ủng hộ tác giả (Buy me a coffee)",
        "donate.card_title": "☕ Ủng hộ tác giả (Buy me a coffee)",
        "donate.bank_label": "Ngân hàng:",
        "donate.acc_num_label": "Số tài khoản:",
        "donate.acc_name_label": "Chủ tài khoản:",
        "donate.note_label": "Nội dung CK:",
        "donate.copy_acc": "Copy STK",
        "donate.copy_note": "Copy nội dung",
        "donate.copied_acc": "✓ Đã copy STK!",
        "donate.copied_note": "✓ Đã copy!",
        "donate.popup_acc": "Đã copy số tài khoản!",
        "donate.popup_note": "Đã copy nội dung chuyển khoản!",
        "donate.caption": "Nếu DLD QuickDrop giúp ích cho công việc của bạn, mời tác giả một ly cà phê nhé ☕",

        # Dashboard View
        "dash.status.online_pill": "Máy chủ đang chạy",
        "dash.status.offline_pill": "Máy chủ đã dừng",
        "dash.status.endpoint": "{base_url}  ·  IP dự phòng: {ip}:{port}  ({mdns_tag})",
        "dash.status.mdns_active": "mDNS: {host}",
        "dash.status.mdns_ip": "Chế độ IP",
        "dash.status.copy_url": "Copy URL",
        "dash.status.copied_url": "Đã copy!",
        "dash.status.start_btn": "Bật máy chủ",
        "dash.status.stop_btn": "Dừng máy chủ",
        "dash.folder.title": "Thư mục lưu Ảnh / Video",
        "dash.folder.choose_btn": "Đổi thư mục Ảnh",
        "dash.folder.open_btn": "Mở thư mục",
        "dash.folder.dialog_title": "Chọn thư mục lưu Ảnh & Video",
        "dash.folder.err_title": "Lỗi thư mục",
        "dash.folder.err_body": "Không thể dùng thư mục:\n{exc}",
        "dash.quality.title": "Chất lượng truyền mặc định (Phím tắt & Truyền tệp)",
        "dash.quality.sub": "Ảnh gốc giữ nguyên 100% dung lượng; Tối ưu HD giúp giảm ~65–75% MB ảnh lớn.",
        "dash.quality.original": "Ảnh gốc (Giữ nguyên)",
        "dash.quality.optimized": "Tối ưu HD (Tiết kiệm MB)",
        "dash.kpi.devices": "Thiết bị đã kết nối",
        "dash.kpi.today": "Tệp nhận hôm nay",
        "dash.kpi.storage": "Tổng dung lượng đã nhận",
        "dash.qr.title": "Ghép nối iPhone (Quét QR)",
        "dash.qr.sub": "Dùng Camera iPhone quét → cài 2 Phím tắt → 1 chạm tự động lưu cấu hình.",
        "dash.qr.push_tip": "Mẹo: Bật thông báo đẩy ntfy trong Cài đặt để báo cho iPhone ngay khi PC gửi tệp.",
        "dash.qr.btn_new": "Tạo mã QR mới",
        "dash.qr.code_prefix": "Mã: {code}",
        "dash.qr.none": "Chưa có mã QR hoạt động",
        "dash.qr.used": "QR đã dùng (1 lần) — bấm Tạo mã QR mới",
        "dash.qr.expired": "Mã QR đã hết hạn — bấm Tạo mã QR mới",
        "dash.qr.expires_dash": "Hết hạn sau —",
        "dash.qr.expires_in": "Hết hạn sau {mins:02d}:{secs:02d}",
        "dash.group.server": "Trạng thái Máy chủ",
        "dash.group.storage": "Thư mục Ảnh & Chất lượng mặc định",
        "dash.group.stats": "Thống kê tổng quan",
        "dash.group.qr": "Ghép nối QR dùng 1 lần",
        "dash.group.recent": "Truyền tải gần đây",
        "dash.recent.title": "Truyền tải gần đây",
        "dash.recent.col.file": "Tên tệp",
        "dash.recent.col.cat": "Loại",
        "dash.recent.col.size": "Dung lượng",
        "dash.recent.col.device": "Thiết bị",
        "dash.recent.col.time": "Thời gian",

        # Send to iPhone View
        "send.top.title": "Gửi tệp từ Windows sang iPhone",
        "send.top.device": "iPhone nhận:",
        "send.top.refresh_dev": "Làm mới thiết bị",
        "send.top.no_devices": "Chưa có iPhone đang kết nối (hãy quét QR trước)",
        "send.top.quality": "Chất lượng ảnh:",
        "send.top.q_orig": "Gốc (Không nén)",
        "send.top.q_opt": "Tối ưu HD (Kiểu Zalo, giảm 65–75% MB)",
        "send.drop.title": "Kéo thả Ảnh, Video hoặc Tệp vào đây",
        "send.drop.sub": "Hỗ trợ chọn nhiều tệp · Video 4K và tài liệu được giữ nguyên gốc",
        "send.drop.btn_files": "Chọn Tệp...",
        "send.drop.btn_clear": "Xóa danh sách",
        "send.drop.summary_empty": "Chưa chọn tệp nào",
        "send.drop.summary_count": "{count} tệp · {size}",
        "send.drop.btn_send": "Gửi sang iPhone",
        "send.drop.btn_preparing": "Đang chuẩn bị...",
        "send.staged.col.file": "Tên tệp",
        "send.staged.col.cat": "Loại",
        "send.staged.col.size": "Dung lượng gốc",
        "send.staged.col.remove": "Xóa",
        "send.ready.title_tpl": "Đã sẵn sàng cho {device} ({count} tệp)",
        "send.ready.title_idle": "Đã sẵn sàng trên iPhone",
        "send.ready.desc": (
            "1 chạm: Chạy Phím tắt 'Nhận DLD QuickDrop' (lưu thẳng vào Ảnh), "
            "bấm 'Nhận & Tải về' trên Safari, hoặc quét mã QR này bằng Camera iPhone."
        ),
        "send.outbound.title": "Danh sách gửi đi (Windows → iPhone)",
        "send.outbound.col.dest": "Thiết bị nhận",
        "send.outbound.col.files": "Tệp",
        "send.outbound.col.quality": "Chất lượng",
        "send.outbound.col.size": "Dung lượng (Gốc → Gửi)",
        "send.outbound.col.status": "Trạng thái",
        "send.outbound.col.action": "Thao tác",
        "send.outbound.more": " (+{n} tệp khác)",
        "send.outbound.sending": "Đang gửi {name}...",
        "send.outbound.progress": "Đang gửi {name}: {sent} / {total} · {speed}",
        "send.msg.no_device_title": "Chưa chọn thiết bị",
        "send.msg.no_device_body": "Hãy ghép đôi và kết nối một chiếc iPhone trước.",
        "send.msg.empty_title": "Chưa chọn tệp",
        "send.msg.empty_body": "Vui lòng chọn hoặc kéo thả ít nhất một tệp.",
        "send.msg.failed_title": "Gửi thất bại",
        "send.msg.cancel_title": "Hủy truyền tệp",
        "send.msg.dialog_files": "Chọn Ảnh, Video hoặc Tệp để gửi sang iPhone",

        # Transfers View
        "xfer.active.title": "Đang truyền tải trực tiếp",
        "xfer.active.empty": "Hiện không có tiến trình truyền nào đang chạy.",
        "xfer.active.starting": "{name} — đang bắt đầu...",
        "xfer.active.sending": "Đang gửi",
        "xfer.active.receiving": "Đang nhận",
        "xfer.filter.search": "Tìm tên tệp...",
        "xfer.filter.dir.all": "Tất cả chiều",
        "xfer.filter.dir.in": "iPhone → PC",
        "xfer.filter.dir.out": "PC → iPhone",
        "xfer.filter.cat.all": "Tất cả loại",
        "xfer.filter.cat.photos": "Ảnh",
        "xfer.filter.cat.videos": "Video",
        "xfer.filter.cat.files": "Tệp",
        "xfer.filter.status.all": "Tất cả trạng thái",
        "xfer.filter.status.pending": "Đang chờ",
        "xfer.filter.status.accepted": "Đã nhận lệnh",
        "xfer.filter.status.completed": "Hoàn tất",
        "xfer.filter.status.failed": "Thất bại",
        "xfer.filter.status.cancelled": "Đã hủy",
        "xfer.filter.status.declined": "Từ chối",
        "xfer.table.col.file": "Tên tệp",
        "xfer.table.col.dir": "Chiều",
        "xfer.table.col.size": "Chất lượng / Dung lượng",
        "xfer.table.col.speed": "Tốc độ",
        "xfer.table.col.status": "Trạng thái",
        "xfer.table.col.device": "Thiết bị",
        "xfer.table.col.time": "Thời gian",
        "xfer.table.col.type": "Loại",
        "xfer.table.col.actions": "Thao tác",
        "xfer.btn.folder": "Thư mục",
        "xfer.msg.cancel_title": "Hủy truyền tệp",
        "xfer.confirm_delete.title": "Xóa tệp",
        "xfer.confirm_delete.body": "Xóa '{filename}' khỏi ổ đĩa và xóa khỏi lịch sử?",

        # Devices View
        "dev.title": "Thiết bị đã ghép đôi",
        "dev.sub": "Chỉ các thiết bị đã ghép đôi và còn token hợp lệ mới có thể truyền tệp.",
        "dev.group.controls": "Quản lý Thiết bị & Phiên QR",
        "dev.group.list": "Danh sách Thiết bị đã ghép đôi",
        "dev.btn.revoke_qr": "Hủy các mã QR đang chờ",
        "dev.btn.dedup": "Dọn thiết bị trùng",
        "dev.btn.clear_all": "Xóa tất cả",
        "dev.table.col.name": "Tên thiết bị",
        "dev.table.col.type": "Loại",
        "dev.table.col.ip": "IP gần nhất",
        "dev.table.col.mode": "Loại phiên",
        "dev.table.col.status": "Trạng thái",
        "dev.table.col.last_seen": "Hoạt động cuối",
        "dev.table.col.actions": "Thao tác",
        "dev.mode.permanent": "Cố định",
        "dev.mode.temporary": "Tạm (Quán)",
        "dev.status.connected": "Đã kết nối",
        "dev.status.disconnected": "Ngắt kết nối",
        "dev.status.revoked": "Đã thu hồi",
        "dev.btn.disconnect": "Ngắt kết nối",
        "dev.btn.reconnect": "Kết nối lại",
        "dev.btn.revoke": "Thu hồi",
        "dev.status.permanent": "Đã thu hồi",
        "dev.confirm_revoke.title": "Thu hồi thiết bị",
        "dev.confirm_revoke.body": "Thu hồi vĩnh viễn '{name}'? Thiết bị sẽ phải quét mã QR mới để kết nối lại.",
        "dev.msg.qr_revoked.title": "Đã hủy phiên QR",
        "dev.msg.qr_revoked.body": "Đã vô hiệu hóa {count} mã QR ghép nối đang hoạt động.",
        "dev.msg.dedup.title": "Dọn thiết bị trùng",
        "dev.msg.dedup.body": "Đã gộp {groups} nhóm và xóa {removed} bản ghi thiết bị trùng.",
        "dev.msg.dedup.none": "Không có thiết bị nào bị trùng.",
        "dev.confirm_clear.title": "Xóa tất cả thiết bị",
        "dev.confirm_clear.body": "Thu hồi toàn bộ token và xóa sạch danh sách thiết bị?",
        "dev.msg.clear.title": "Đã dọn danh sách thiết bị",
        "dev.msg.clear.body": "Đã thu hồi và dọn {count} bản ghi thiết bị.",

        # Settings View
        "set.sec.title": "Bảo mật Wi-Fi công cộng & Phiên ghép nối",
        "set.sec.cafe_chk": "Chế độ quán cà phê (Tối đa 1 máy, QR 1 lần 60s, popup xác nhận, phiên tạm)",
        "set.sec.cafe_hint": "Phiên tạm ở chế độ quán cà phê sẽ tự động thu hồi sau 30 phút không hoạt động hoặc khi tắt ứng dụng.",
        "set.sec.max_devices": "Số thiết bị tối đa cùng lúc",
        "set.sec.approval_chk": "Hiện hộp thoại xác nhận trên PC khi có thiết bị lạ quét QR",
        "set.sec.idle_timeout": "Tự thu hồi nếu không hoạt động",
        "set.sec.idle_disabled": "Tắt (Giữ kết nối vĩnh viễn)",
        "set.sec.idle_suffix": " phút",
        "set.net.title": "Cài đặt Máy chủ & Mạng",
        "set.net.language": "Ngôn ngữ giao diện",
        "set.net.lang.vi": "🇻🇳 Tiếng Việt (Vietnamese)",
        "set.net.lang.en": "🇺🇸 English (Tiếng Anh)",
        "set.net.server_name": "Tên hiển thị của PC",
        "set.net.mdns_host": "Tên miền nội bộ mDNS (.local)",
        "set.net.mdns_ph": "dld-quickdrop (quảng bá dld-quickdrop.local)",
        "set.net.save_dir": "Thư mục lưu tệp chung",
        "set.net.photos_dir": "Thư mục Ảnh / Video (Tùy chọn)",
        "set.net.photos_ph": "Mặc định: <Thư mục lưu>\\Photos",
        "set.net.port": "Cổng lắng nghe (Port)",
        "set.net.interface": "Card mạng LAN (IP dự phòng)",
        "set.net.iface_auto": "Tự động (Card mạng LAN chính)",
        "set.net.iface_primary": " (Chính)",
        "set.net.max_size": "Dung lượng tệp tối đa",
        "set.net.max_size_unlimited": "Không giới hạn (Unlimited)",
        "set.net.concurrency": "Số luồng tải lên đồng thời",
        "set.net.ttl": "Thời hạn mã QR (giây)",
        "set.net.ttl_suffix": " giây",
        "set.net.quality_default": "Chất lượng ảnh mặc định",
        "set.net.quality.orig": "Ảnh gốc (Giữ nguyên 100%, không nén)",
        "set.net.quality.opt": "Tối ưu HD (Kiểu Zalo, giảm 65–75% MB)",
        "set.net.max_edge": "Cạnh dài tối đa khi tối ưu",
        "set.net.jpeg_q": "Chất lượng JPEG tối ưu",
        "set.net.chk.mdns": "Bật tự động tìm qua mDNS (.local) trong mạng LAN",
        "set.net.chk.autostart": "Tự động chạy ngầm cùng Windows khi khởi động",
        "set.net.chk.minimized": "Khởi động thu nhỏ vào Khay hệ thống (System Tray)",
        "set.net.chk.notif": "Hiển thị thông báo Windows khi nhận được tệp mới",
        "set.net.fw_checking": "Tường lửa LAN Windows: Đang kiểm tra...",
        "set.net.fw_allowed": "Tường lửa LAN Windows: Đã mở cổng TCP {port} (Mạng riêng tư).",
        "set.net.fw_missing": "Tường lửa LAN Windows: Chưa có quy tắc cho cổng TCP {port}.",
        "set.net.btn.firewall": "Cấu hình Tường lửa LAN",
        "set.net.btn.save": "Lưu & Áp dụng Cài đặt",
        "set.net.dialog.save_dir": "Chọn thư mục lưu tệp chung",
        "set.net.dialog.photos_dir": "Chọn thư mục lưu Ảnh & Video",
        "set.push.title": "Thông báo đẩy iPhone (ntfy)",
        "set.push.chk": "Thông báo cho iPhone khi PC gửi tệp",
        "set.push.topic": "URL Topic Thông báo đẩy",
        "set.push.placeholder": "https://ntfy.sh/dld-quickdrop-<ma_bi_mat>",
        "set.push.btn.gen": "Tạo Topic ngẫu nhiên",
        "set.push.btn.copy": "Copy Topic",
        "set.push.btn.test": "Gửi thử",
        "set.push.btn.sending": "Đang gửi...",
        "set.push.hint_none": "Tên Topic ntfy trên iPhone: Chưa cấu hình",
        "set.push.hint_set": "Tên Topic ntfy cần đăng ký trên iPhone: {topic}",
        "set.push.guide": (
            "Hướng dẫn thiết lập (ntfy + Tự động hóa iOS):\n"
            "1. Bấm 'Tạo Topic ngẫu nhiên' ở trên (hoặc dán URL topic ntfy của bạn) và bật thông báo.\n"
            "2. Cài app miễn phí 'ntfy' trên iPhone (App Store), bấm '+', và đăng ký đúng Tên Topic hiển thị ở trên.\n"
            "3. Chạy Phím tắt 'Nhận DLD QuickDrop' (đã cài sẵn khi quét QR) hoặc tạo Tự động hóa iOS khi có thông báo 'DLD QuickDrop' để tải thẳng về Ảnh."
        ),
        "set.storage.title": "Quản lý Dung lượng",
        "set.storage.btn.clean": "Dọn tệp tạm chưa hoàn tất",
        "set.storage.btn.refresh": "Làm mới dung lượng",
        "set.storage.summary": (
            "Thư mục gốc: {save_dir}\n"
            "Thư mục Ảnh: {photos_dir}\n"
            "Ảnh: {p_cnt} tệp ({p_bytes})   ·   Video: {v_cnt} tệp ({v_bytes})   ·   Tệp khác: {f_cnt} tệp ({f_bytes})\n"
            "Tệp tạm (.incoming): {t_cnt} tệp ({t_bytes})   ·   Dung lượng trống ổ đĩa: {free_bytes}"
        ),
        "set.msg.fw_title": "Cấu hình Tường lửa",
        "set.msg.clean_title": "Dọn dẹp hoàn tất",
        "set.msg.clean_body": "Đã xóa {removed} tệp tạm chưa hoàn tất.",
        "set.msg.push_topic_title": "Topic thông báo đẩy",
        "set.msg.push_topic_empty": "Hãy bấm Tạo Topic ngẫu nhiên hoặc nhập URL Topic trước.",
        "set.msg.push_copied_title": "Đã copy Tên Topic",
        "set.msg.push_copied_body": "Đã copy '{topic}' vào bộ nhớ tạm.\nDán tên này vào ứng dụng ntfy trên iPhone.",
        "set.msg.push_invalid_title": "URL Topic không hợp lệ",
        "set.msg.push_missing_title": "Thiếu Topic URL",
        "set.msg.push_missing_body": "Hãy bấm 'Tạo Topic ngẫu nhiên' hoặc nhập Topic URL trước.",
        "set.msg.push_ok_title": "Gửi thử Push thành công",
        "set.msg.push_fail_title": "Gửi thử Push thất bại",
        "set.msg.push_test_body": "DLD QuickDrop: Thông báo đẩy thử nghiệm từ máy tính Windows.",
        "set.msg.invalid_dir_title": "Thư mục không hợp lệ",
        "set.msg.invalid_dir_body": "Thư mục lưu không được để trống.",
        "set.msg.dir_err_title": "Lỗi thư mục",
        "set.msg.dir_err_body": "Không thể sử dụng thư mục:\n{exc}",
        "set.msg.pdir_err_title": "Lỗi thư mục Ảnh",
        "set.msg.pdir_err_body": "Không thể sử dụng thư mục Ảnh:\n{exc}",
        "set.msg.autostart_warn_title": "Cảnh báo Tự khởi động",
        "set.msg.autostart_warn_body": "Đã lưu cài đặt, nhưng cập nhật Registry Tự khởi động Windows bị lỗi:\n{err}",
        "set.msg.saved_title": "Đã lưu cài đặt",
        "set.msg.saved_body": "Cài đặt đã được áp dụng.",

        # Categories & Status helpers
        "cat.photos": "Ảnh",
        "cat.photo": "Ảnh",
        "cat.videos": "Video",
        "cat.video": "Video",
        "cat.files": "Tệp",
        "status.pending": "Đang chờ",
        "status.accepted": "Đã nhận",
        "status.transferring": "Đang truyền",
        "status.completed": "Hoàn tất",
        "status.failed": "Lỗi",
        "status.cancelled": "Đã hủy",
        "status.declined": "Từ chối",
        "status.expired": "Hết hạn",
        "qual.original": "Gốc",
        "qual.optimized": "Tối ưu HD",
    },
}


def tr(lang: str | None, key: str, **kwargs: Any) -> str:
    """Translate a key using the requested language, falling back cleanly."""
    code = normalize_language(lang)
    table = TRANSLATIONS.get(code, TRANSLATIONS["en"])
    text = table.get(key) or TRANSLATIONS["en"].get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def tr_status(lang: str | None, raw_status: str) -> str:
    """Translate a backend transfer status string cleanly."""
    key = f"status.{(raw_status or '').strip().lower()}"
    translated = tr(lang, key)
    return raw_status.capitalize() if translated == key else translated


def tr_category(lang: str | None, raw_cat: str) -> str:
    """Translate a backend file category string cleanly."""
    key = f"cat.{(raw_cat or '').strip().lower()}"
    translated = tr(lang, key)
    return raw_cat.capitalize() if translated == key else translated
