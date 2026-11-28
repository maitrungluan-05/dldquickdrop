"""Application settings, Windows autostart registry toggle, and storage cleanup view."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.api.deps import AppContainer
from app.core.network import list_lan_ipv4_addresses, resolve_advertised_ip
from app.core.system_integration import (
    check_windows_firewall_rule,
    configure_windows_firewall,
    is_windows_autostart_enabled,
    set_windows_autostart,
)
from app.services.push_notifier import (
    extract_ntfy_topic_name,
    generate_random_ntfy_topic_url,
    send_push_notification,
    validate_push_topic_url,
)
from desktop.ui.formatters import format_bytes

logger = logging.getLogger("quickdrop.settings_ui")


class _PushTestBridge(QObject):
    finished = Signal(bool, str)


class SettingsView(QWidget):
    """Settings and storage management screen."""

    settings_applied = Signal(bool)  # emits port_changed bool

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._push_bridge = _PushTestBridge(self)
        self._push_bridge.finished.connect(self._on_push_test_finished)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        # Transfer & Network Settings Card
        net_card = QFrame()
        net_card.setProperty("class", "card")
        net_lay = QVBoxLayout(net_card)
        net_lay.setContentsMargins(16, 16, 16, 16)
        net_title = QLabel("Receiver & Network Settings")
        net_title.setProperty("class", "cardTitle")
        net_lay.addWidget(net_title)

        form = QFormLayout()
        form.setSpacing(10)

        self.server_name_edit = QLineEdit()

        dir_row = QHBoxLayout()
        self.save_dir_edit = QLineEdit()
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_dir)
        open_dir_btn = QPushButton("Open")
        open_dir_btn.clicked.connect(self._open_save_dir)
        dir_row.addWidget(self.save_dir_edit, 1)
        dir_row.addWidget(browse_btn)
        dir_row.addWidget(open_dir_btn)

        photos_row = QHBoxLayout()
        self.photos_dir_edit = QLineEdit()
        self.photos_dir_edit.setPlaceholderText("Default: <Save Directory>\\Photos")
        photos_browse_btn = QPushButton("Browse")
        photos_browse_btn.clicked.connect(self._browse_photos_dir)
        photos_reset_btn = QPushButton("Reset")
        photos_reset_btn.clicked.connect(lambda: self.photos_dir_edit.setText(""))
        photos_row.addWidget(self.photos_dir_edit, 1)
        photos_row.addWidget(photos_browse_btn)
        photos_row.addWidget(photos_reset_btn)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)

        self.iface_combo = QComboBox()

        self.max_size_spin = QSpinBox()
        self.max_size_spin.setRange(10, 20480)
        self.max_size_spin.setSuffix(" MB")

        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 8)

        self.ttl_spin = QSpinBox()
        self.ttl_spin.setRange(1, 30)
        self.ttl_spin.setSuffix(" min")

        self.quality_combo = QComboBox()
        self.quality_combo.addItem("Original (Full Quality, Zero Compression)", "original")
        self.quality_combo.addItem("Optimized HD (Zalo-style, Save 65–75% MB)", "optimized")

        self.max_edge_spin = QSpinBox()
        self.max_edge_spin.setRange(1280, 4096)
        self.max_edge_spin.setSingleStep(128)
        self.max_edge_spin.setSuffix(" px")

        self.jpeg_quality_spin = QSpinBox()
        self.jpeg_quality_spin.setRange(60, 95)
        self.jpeg_quality_spin.setSuffix(" %")

        self.mdns_hostname_edit = QLineEdit()
        self.mdns_hostname_edit.setPlaceholderText("dld-quickdrop (advertises dld-quickdrop.local)")

        form.addRow("PC Display Name", self.server_name_edit)
        form.addRow("mDNS Local Hostname (.local)", self.mdns_hostname_edit)
        form.addRow("Save Directory", dir_row)
        form.addRow("Photos Folder (Optional)", photos_row)
        form.addRow("Listening Port", self.port_spin)
        form.addRow("LAN Interface (Fallback IP)", self.iface_combo)
        form.addRow("Max File Size", self.max_size_spin)
        form.addRow("Max Concurrent Uploads", self.concurrency_spin)
        form.addRow("Pairing QR Expiration", self.ttl_spin)
        form.addRow("Default Image Quality", self.quality_combo)
        form.addRow("Optimized Max Long-Edge", self.max_edge_spin)
        form.addRow("Optimized Image Quality", self.jpeg_quality_spin)
        net_lay.addLayout(form)

        # Behavior checkboxes
        self.mdns_chk = QCheckBox("Enable Zero-Config mDNS (.local) discovery on LAN")
        self.autostart_chk = QCheckBox("Auto-start DLD QuickDrop silently when Windows starts")
        self.minimized_chk = QCheckBox("Start minimized in Windows System Tray")
        self.notify_chk = QCheckBox("Show Windows notification when files arrive")
        net_lay.addWidget(self.mdns_chk)
        net_lay.addWidget(self.autostart_chk)
        net_lay.addWidget(self.minimized_chk)
        net_lay.addWidget(self.notify_chk)

        fw_row = QHBoxLayout()
        self.firewall_status_label = QLabel("Windows LAN Firewall: Checking...")
        self.firewall_status_label.setProperty("class", "muted")
        self.firewall_btn = QPushButton("Configure LAN Firewall")
        self.firewall_btn.clicked.connect(self._configure_firewall)
        fw_row.addWidget(self.firewall_status_label, 1)
        fw_row.addWidget(self.firewall_btn)
        net_lay.addLayout(fw_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        save_btn = QPushButton("Save & Apply Settings")
        save_btn.setProperty("class", "primaryBtn")
        save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(save_btn)
        net_lay.addLayout(btn_row)
        root.addWidget(net_card)

        # iPhone Push Notifications Card (ntfy)
        push_card = QFrame()
        push_card.setProperty("class", "card")
        push_lay = QVBoxLayout(push_card)
        push_lay.setContentsMargins(16, 16, 16, 16)
        push_lay.setSpacing(10)

        push_title = QLabel("iPhone Push Notifications (ntfy)")
        push_title.setProperty("class", "cardTitle")
        push_lay.addWidget(push_title)

        self.push_notify_chk = QCheckBox("Notify iPhone when sending files")
        push_lay.addWidget(self.push_notify_chk)

        push_form = QFormLayout()
        push_form.setSpacing(10)
        topic_row = QHBoxLayout()
        self.push_topic_edit = QLineEdit()
        self.push_topic_edit.setPlaceholderText("https://ntfy.sh/dld-quickdrop-<random_secret_topic>")
        self.push_topic_edit.textChanged.connect(self._update_push_topic_hint)

        self.gen_topic_btn = QPushButton("Generate Random Topic")
        self.gen_topic_btn.clicked.connect(self._generate_random_push_topic)
        self.copy_topic_btn = QPushButton("Copy Topic")
        self.copy_topic_btn.clicked.connect(self._copy_push_topic)
        self.test_push_btn = QPushButton("Send Test")
        self.test_push_btn.clicked.connect(self._send_test_push)

        topic_row.addWidget(self.push_topic_edit, 1)
        topic_row.addWidget(self.gen_topic_btn)
        topic_row.addWidget(self.copy_topic_btn)
        topic_row.addWidget(self.test_push_btn)
        push_form.addRow("Push Notification Topic URL", topic_row)
        push_lay.addLayout(push_form)

        self.push_topic_name_label = QLabel("iPhone ntfy Topic Name: Not configured")
        self.push_topic_name_label.setProperty("class", "muted")
        self.push_topic_name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        push_lay.addWidget(self.push_topic_name_label)

        push_guide = QLabel(
            "Setup Guide (ntfy + iOS Automation):\n"
            "1. Click 'Generate Random Topic' above (or paste your own ntfy/HTTP topic URL) and enable notifications.\n"
            "2. Install the free 'ntfy' app on iPhone (App Store), tap '+', and subscribe to the Topic Name shown above.\n"
            "3. Set up your 'Receive from PC' Apple Shortcut (POST /api/v1/outbound/shortcut/pull → loop 'files' → GET download_url → Save to Photo Album) and trigger it via Shortcuts, Lock Screen Widget, or iOS Automation whenever a high-priority 'DLD QuickDrop' alert arrives."
        )
        push_guide.setProperty("class", "muted")
        push_guide.setWordWrap(True)
        push_guide.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        push_lay.addWidget(push_guide)

        push_btn_row = QHBoxLayout()
        push_btn_row.addStretch()
        push_save_btn = QPushButton("Save & Apply Settings")
        push_save_btn.setProperty("class", "primaryBtn")
        push_save_btn.clicked.connect(self._save_settings)
        push_btn_row.addWidget(push_save_btn)
        push_lay.addLayout(push_btn_row)
        root.addWidget(push_card)

        # Storage Card
        storage_card = QFrame()
        storage_card.setProperty("class", "card")
        st_lay = QVBoxLayout(storage_card)
        st_lay.setContentsMargins(16, 16, 16, 16)
        st_lay.setSpacing(8)
        st_title = QLabel("Storage Management")
        st_title.setProperty("class", "cardTitle")
        self.storage_summary_label = QLabel("")
        self.storage_summary_label.setProperty("class", "muted")
        self.storage_summary_label.setWordWrap(True)

        st_btns = QHBoxLayout()
        clean_temp_btn = QPushButton("Clean Incomplete Temp Files")
        clean_temp_btn.clicked.connect(self._clean_temp)
        refresh_st_btn = QPushButton("Refresh Storage")
        refresh_st_btn.clicked.connect(self.refresh_storage)
        st_btns.addWidget(clean_temp_btn)
        st_btns.addWidget(refresh_st_btn)
        st_btns.addStretch()

        st_lay.addWidget(st_title)
        st_lay.addWidget(self.storage_summary_label)
        st_lay.addLayout(st_btns)
        root.addWidget(storage_card)
        root.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll)
        self.load_from_config()

    def load_from_config(self) -> None:
        cfg = self.container.config
        self.server_name_edit.setText(cfg.server_name)
        self.mdns_hostname_edit.setText(cfg.mdns_hostname)
        self.mdns_chk.setChecked(cfg.mdns_enabled)
        self.save_dir_edit.setText(str(cfg.received_dir))
        self.photos_dir_edit.setText(str(cfg.photos_dir) if cfg.photos_dir else "")
        self.port_spin.setValue(cfg.port)
        self.max_size_spin.setValue(cfg.max_file_size_mb)
        self.concurrency_spin.setValue(cfg.max_concurrent_uploads)
        self.ttl_spin.setValue(max(1, cfg.pairing_ttl_seconds // 60))
        q_idx = self.quality_combo.findData(cfg.default_quality_mode)
        self.quality_combo.setCurrentIndex(q_idx if q_idx >= 0 else 0)
        self.max_edge_spin.setValue(cfg.compression_max_edge)
        self.jpeg_quality_spin.setValue(cfg.compression_jpeg_quality)
        self.autostart_chk.setChecked(cfg.auto_start or is_windows_autostart_enabled())
        self.minimized_chk.setChecked(cfg.start_minimized)
        self.notify_chk.setChecked(cfg.notifications_enabled)
        self.push_notify_chk.setChecked(cfg.push_notify_enabled)
        self.push_topic_edit.setText(cfg.push_topic_url)
        self._update_push_topic_hint()
        self._refresh_firewall_status()

        self.iface_combo.clear()
        self.iface_combo.addItem("Auto (Primary Active LAN IP)", "auto")
        for item in list_lan_ipv4_addresses():
            label = f"{item['interface']} — {item['ip']}"
            if item["is_primary"] == "true":
                label += " (Primary)"
            self.iface_combo.addItem(label, item["ip"])

        idx = self.iface_combo.findData(cfg.preferred_interface)
        self.iface_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.refresh_storage()

    def refresh_storage(self) -> None:
        st = self.container.file_manager.get_storage_summary()
        text = (
            f"Base Location: {st['save_directory']}\n"
            f"Photos Location: {st['photos_directory']}\n"
            f"Photos: {st['photos_count']} files ({format_bytes(int(st['photos_bytes']))})   ·   "
            f"Videos: {st['videos_count']} files ({format_bytes(int(st['videos_bytes']))})   ·   "
            f"Files: {st['files_count']} files ({format_bytes(int(st['files_bytes']))})\n"
            f"Temporary (.incoming): {st['temp_count']} files ({format_bytes(int(st['temp_bytes']))})   ·   "
            f"Drive Free Space: {format_bytes(int(st['disk_free_bytes']))}"
        )
        self.storage_summary_label.setText(text)

    def _browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Save Directory", self.save_dir_edit.text().strip()
        )
        if chosen:
            self.save_dir_edit.setText(chosen)

    def _browse_photos_dir(self) -> None:
        start = self.photos_dir_edit.text().strip() or str(
            self.container.file_manager.get_category_dir("photos")
        )
        chosen = QFileDialog.getExistingDirectory(self, "Select Photos Folder", start)
        if chosen:
            self.photos_dir_edit.setText(chosen)

    def _open_save_dir(self) -> None:
        target = Path(self.save_dir_edit.text().strip() or self.container.config.received_dir)
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(target)])

    def _refresh_firewall_status(self) -> None:
        port = int(self.port_spin.value())
        if check_windows_firewall_rule(port):
            self.firewall_status_label.setText(
                f"Windows LAN Firewall: Allowed for TCP port {port} (Private network)."
            )
        else:
            self.firewall_status_label.setText(
                f"Windows LAN Firewall: No rule detected for TCP port {port}."
            )

    def _configure_firewall(self) -> None:
        port = int(self.port_spin.value())
        ok, msg = configure_windows_firewall(port, allow_uac_prompt=True)
        self._refresh_firewall_status()
        if ok:
            QMessageBox.information(self, "Firewall Configuration", msg)
        else:
            QMessageBox.warning(self, "Firewall Configuration", msg)

    def _clean_temp(self) -> None:
        removed = self.container.file_manager.cleanup_stale_temp_files(max_age_seconds=0)
        self.refresh_storage()
        QMessageBox.information(
            self, "Cleanup Complete", f"Removed {removed} incomplete temporary file(s)."
        )

    def _update_push_topic_hint(self) -> None:
        topic_name = extract_ntfy_topic_name(self.push_topic_edit.text())
        if topic_name:
            self.push_topic_name_label.setText(f"iPhone ntfy Topic Name to subscribe: {topic_name}")
        else:
            self.push_topic_name_label.setText("iPhone ntfy Topic Name: Not configured")

    def _generate_random_push_topic(self) -> None:
        self.push_topic_edit.setText(generate_random_ntfy_topic_url())
        self.push_notify_chk.setChecked(True)

    def _copy_push_topic(self) -> None:
        topic_name = extract_ntfy_topic_name(self.push_topic_edit.text()) or self.push_topic_edit.text().strip()
        if not topic_name:
            QMessageBox.information(
                self,
                "Push Topic",
                "Generate or enter a Push Notification Topic URL first.",
            )
            return
        QGuiApplication.clipboard().setText(topic_name)
        QMessageBox.information(
            self,
            "Copied Topic Name",
            f"Copied '{topic_name}' to clipboard.\nPaste this Topic Name in the ntfy iOS app.",
        )

    def _send_test_push(self) -> None:
        raw_url = self.push_topic_edit.text().strip()
        try:
            cleaned = validate_push_topic_url(raw_url)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Push Topic URL", str(exc))
            return
        if not cleaned:
            QMessageBox.warning(
                self,
                "Push Topic Missing",
                "Click 'Generate Random Topic' or enter a Push Notification Topic URL first.",
            )
            return

        self.test_push_btn.setEnabled(False)
        self.test_push_btn.setText("Sending...")

        def _work() -> None:
            ok, msg = send_push_notification(
                topic_url=cleaned,
                body="DLD QuickDrop: Test push notification from Windows PC.",
                title="DLD QuickDrop",
                priority="high",
            )
            self._push_bridge.finished.emit(ok, msg)

        threading.Thread(target=_work, daemon=True).start()

    def _on_push_test_finished(self, ok: bool, msg: str) -> None:
        self.test_push_btn.setEnabled(True)
        self.test_push_btn.setText("Send Test")
        if ok:
            QMessageBox.information(self, "Push Test Succeeded", msg)
        else:
            QMessageBox.warning(self, "Push Test Failed", msg)

    def _save_settings(self) -> None:
        new_dir = self.save_dir_edit.text().strip()
        if not new_dir:
            QMessageBox.warning(self, "Invalid Directory", "Save directory cannot be empty.")
            return
        dir_path = Path(new_dir).expanduser().resolve()
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Directory Error", f"Cannot use directory:\n{exc}")
            return

        old_port = self.container.config.port
        new_port = int(self.port_spin.value())
        auto_start = self.autostart_chk.isChecked()
        start_min = self.minimized_chk.isChecked()

        try:
            validated_push_url = validate_push_topic_url(self.push_topic_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Push Topic URL", str(exc))
            return

        ok_reg, reg_err = set_windows_autostart(auto_start, start_min)
        if not ok_reg:
            QMessageBox.warning(
                self,
                "Auto Start Warning",
                f"Settings saved, but Windows Auto Start registry update failed:\n{reg_err}",
            )

        updates = {
            "save_directory": str(dir_path),
            "photos_directory": "",
            "port": str(new_port),
            "max_file_size_mb": str(self.max_size_spin.value()),
            "max_concurrent_uploads": str(self.concurrency_spin.value()),
            "pairing_ttl_seconds": str(int(self.ttl_spin.value()) * 60),
            "auto_start": "true" if auto_start else "false",
            "start_minimized": "true" if start_min else "false",
            "notifications_enabled": "true" if self.notify_chk.isChecked() else "false",
            "push_notify_enabled": "true" if self.push_notify_chk.isChecked() else "false",
            "push_topic_url": validated_push_url,
            "preferred_interface": str(self.iface_combo.currentData() or "auto"),
            "server_name": self.server_name_edit.text().strip() or "DLD-PC",
            "mdns_enabled": "true" if self.mdns_chk.isChecked() else "false",
            "mdns_hostname": self.mdns_hostname_edit.text().strip() or "dld-quickdrop",
            "default_quality_mode": str(self.quality_combo.currentData() or "original"),
            "compression_max_edge": str(self.max_edge_spin.value()),
            "compression_jpeg_quality": str(self.jpeg_quality_spin.value()),
        }

        raw_pdir = self.photos_dir_edit.text().strip()
        if raw_pdir:
            pdir_path = Path(raw_pdir).expanduser().resolve()
            try:
                pdir_path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.critical(self, "Photos Directory Error", f"Cannot use photos folder:\n{exc}")
                return
            updates["photos_directory"] = str(pdir_path)

        self.container.config.apply_settings_dict(updates)
        self.container.file_manager.ensure_storage_dirs()
        self.container.transfer_service.refresh_concurrency_limit()
        self.container.repo.set_settings(self.container.config.to_settings_dict())
        if self.container.config.mdns_enabled:
            lan_ip = resolve_advertised_ip(self.container.config.preferred_interface)
            self.container.mdns.update(
                lan_ip,
                self.container.config.port,
                base_hostname=self.container.config.mdns_hostname,
            )
        else:
            self.container.mdns.stop()
        self.refresh_storage()
        self._refresh_firewall_status()

        port_changed = new_port != old_port
        self.settings_applied.emit(port_changed)
        QMessageBox.information(self, "Settings Saved", "Settings have been applied.")
