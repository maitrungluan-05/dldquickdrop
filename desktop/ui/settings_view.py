"""Classic Windows Desktop Settings view with Public Wi-Fi / Cafe Mode security controls."""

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
    QGroupBox,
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
from app.core.i18n import normalize_language, tr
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
from desktop.ui.donate_widget import DonateCard
from desktop.ui.formatters import format_bytes

logger = logging.getLogger("quickdrop.settings_ui")


class _PushTestBridge(QObject):
    finished = Signal(bool, str)


class SettingsView(QWidget):
    """Security, network, push alerts, and storage management screen."""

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
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Public Wi-Fi & Security GroupBox
        self.sec_group = QGroupBox()
        sec_lay = QVBoxLayout(self.sec_group)
        sec_lay.setContentsMargins(8, 8, 8, 8)
        sec_lay.setSpacing(6)

        self.cafe_mode_chk = QCheckBox()
        self.cafe_mode_chk.toggled.connect(self._on_cafe_toggled)
        sec_lay.addWidget(self.cafe_mode_chk)

        self.cafe_hint_lbl = QLabel()
        self.cafe_hint_lbl.setProperty("class", "muted")
        self.cafe_hint_lbl.setWordWrap(True)
        sec_lay.addWidget(self.cafe_hint_lbl)

        sec_form = QFormLayout()
        sec_form.setSpacing(6)
        self._sec_labels: list[tuple[QLabel, str]] = []

        def _add_sec_row(key: str, widget) -> None:
            lbl = QLabel()
            self._sec_labels.append((lbl, key))
            sec_form.addRow(lbl, widget)

        self.max_devices_spin = QSpinBox()
        self.max_devices_spin.setRange(1, 20)

        self.ttl_spin = QSpinBox()
        self.ttl_spin.setRange(30, 1800)
        self.ttl_spin.setSingleStep(15)

        self.idle_timeout_spin = QSpinBox()
        self.idle_timeout_spin.setRange(0, 1440)
        self.idle_timeout_spin.setSingleStep(15)

        _add_sec_row("set.sec.max_devices", self.max_devices_spin)
        _add_sec_row("set.net.ttl", self.ttl_spin)
        _add_sec_row("set.sec.idle_timeout", self.idle_timeout_spin)
        sec_lay.addLayout(sec_form)

        self.approval_chk = QCheckBox()
        sec_lay.addWidget(self.approval_chk)

        sec_btn_row = QHBoxLayout()
        sec_btn_row.addStretch()
        self.sec_save_btn = QPushButton()
        self.sec_save_btn.setProperty("class", "primaryBtn")
        self.sec_save_btn.clicked.connect(self._save_settings)
        sec_btn_row.addWidget(self.sec_save_btn)
        sec_lay.addLayout(sec_btn_row)
        root.addWidget(self.sec_group)

        # Transfer & Network Settings GroupBox
        self.net_group = QGroupBox()
        net_lay = QVBoxLayout(self.net_group)
        net_lay.setContentsMargins(8, 8, 8, 8)
        net_lay.setSpacing(6)

        form = QFormLayout()
        form.setSpacing(6)
        self._form_labels: list[tuple[QLabel, str]] = []

        def _add_form_row(key: str, field_widget) -> None:
            lbl = QLabel()
            self._form_labels.append((lbl, key))
            form.addRow(lbl, field_widget)

        self.lang_combo = QComboBox()
        self.lang_combo.addItem("", "vi")
        self.lang_combo.addItem("", "en")

        self.server_name_edit = QLineEdit()

        dir_row = QHBoxLayout()
        dir_row.setSpacing(4)
        self.save_dir_edit = QLineEdit()
        self.browse_btn = QPushButton()
        self.browse_btn.clicked.connect(self._browse_dir)
        self.open_dir_btn = QPushButton()
        self.open_dir_btn.clicked.connect(self._open_save_dir)
        dir_row.addWidget(self.save_dir_edit, 1)
        dir_row.addWidget(self.browse_btn)
        dir_row.addWidget(self.open_dir_btn)

        photos_row = QHBoxLayout()
        photos_row.setSpacing(4)
        self.photos_dir_edit = QLineEdit()
        self.photos_browse_btn = QPushButton()
        self.photos_browse_btn.clicked.connect(self._browse_photos_dir)
        self.photos_reset_btn = QPushButton()
        self.photos_reset_btn.clicked.connect(lambda: self.photos_dir_edit.setText(""))
        photos_row.addWidget(self.photos_dir_edit, 1)
        photos_row.addWidget(self.photos_browse_btn)
        photos_row.addWidget(self.photos_reset_btn)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)

        self.iface_combo = QComboBox()

        self.max_size_spin = QSpinBox()
        self.max_size_spin.setRange(0, 102400)
        self.max_size_spin.setSuffix(" MB")

        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 16)

        self.quality_combo = QComboBox()
        self.quality_combo.addItem("", "original")
        self.quality_combo.addItem("", "optimized")

        self.max_edge_spin = QSpinBox()
        self.max_edge_spin.setRange(1280, 4096)
        self.max_edge_spin.setSingleStep(128)
        self.max_edge_spin.setSuffix(" px")

        self.jpeg_quality_spin = QSpinBox()
        self.jpeg_quality_spin.setRange(60, 95)
        self.jpeg_quality_spin.setSuffix(" %")

        self.mdns_hostname_edit = QLineEdit()

        _add_form_row("set.net.language", self.lang_combo)
        _add_form_row("set.net.server_name", self.server_name_edit)
        _add_form_row("set.net.mdns_host", self.mdns_hostname_edit)
        _add_form_row("set.net.save_dir", dir_row)
        _add_form_row("set.net.photos_dir", photos_row)
        _add_form_row("set.net.port", self.port_spin)
        _add_form_row("set.net.interface", self.iface_combo)
        _add_form_row("set.net.max_size", self.max_size_spin)
        _add_form_row("set.net.concurrency", self.concurrency_spin)
        _add_form_row("set.net.quality_default", self.quality_combo)
        _add_form_row("set.net.max_edge", self.max_edge_spin)
        _add_form_row("set.net.jpeg_q", self.jpeg_quality_spin)
        net_lay.addLayout(form)

        # Behavior checkboxes
        self.mdns_chk = QCheckBox()
        self.autostart_chk = QCheckBox()
        self.minimized_chk = QCheckBox()
        self.notify_chk = QCheckBox()
        net_lay.addWidget(self.mdns_chk)
        net_lay.addWidget(self.autostart_chk)
        net_lay.addWidget(self.minimized_chk)
        net_lay.addWidget(self.notify_chk)

        fw_row = QHBoxLayout()
        self.firewall_status_label = QLabel()
        self.firewall_status_label.setProperty("class", "muted")
        self.firewall_btn = QPushButton()
        self.firewall_btn.clicked.connect(self._configure_firewall)
        fw_row.addWidget(self.firewall_status_label, 1)
        fw_row.addWidget(self.firewall_btn)
        net_lay.addLayout(fw_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.save_btn = QPushButton()
        self.save_btn.setProperty("class", "primaryBtn")
        self.save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(self.save_btn)
        net_lay.addLayout(btn_row)
        root.addWidget(self.net_group)

        # iPhone Push Notifications GroupBox (ntfy)
        self.push_group = QGroupBox()
        push_lay = QVBoxLayout(self.push_group)
        push_lay.setContentsMargins(8, 8, 8, 8)
        push_lay.setSpacing(6)

        self.push_notify_chk = QCheckBox()
        push_lay.addWidget(self.push_notify_chk)

        push_form = QFormLayout()
        push_form.setSpacing(6)
        topic_row = QHBoxLayout()
        topic_row.setSpacing(4)
        self.push_topic_edit = QLineEdit()
        self.push_topic_edit.textChanged.connect(self._update_push_topic_hint)

        self.gen_topic_btn = QPushButton()
        self.gen_topic_btn.clicked.connect(self._generate_random_push_topic)
        self.copy_topic_btn = QPushButton()
        self.copy_topic_btn.clicked.connect(self._copy_push_topic)
        self.test_push_btn = QPushButton()
        self.test_push_btn.clicked.connect(self._send_test_push)

        topic_row.addWidget(self.push_topic_edit, 1)
        topic_row.addWidget(self.gen_topic_btn)
        topic_row.addWidget(self.copy_topic_btn)
        topic_row.addWidget(self.test_push_btn)
        self.push_topic_lbl = QLabel()
        push_form.addRow(self.push_topic_lbl, topic_row)
        push_lay.addLayout(push_form)

        self.push_topic_name_label = QLabel()
        self.push_topic_name_label.setProperty("class", "muted")
        self.push_topic_name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        push_lay.addWidget(self.push_topic_name_label)

        self.push_guide = QLabel()
        self.push_guide.setProperty("class", "muted")
        self.push_guide.setWordWrap(True)
        self.push_guide.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        push_lay.addWidget(self.push_guide)

        push_btn_row = QHBoxLayout()
        push_btn_row.addStretch()
        self.push_save_btn = QPushButton()
        self.push_save_btn.setProperty("class", "primaryBtn")
        self.push_save_btn.clicked.connect(self._save_settings)
        push_btn_row.addWidget(self.push_save_btn)
        push_lay.addLayout(push_btn_row)
        root.addWidget(self.push_group)

        # Storage GroupBox
        self.storage_group = QGroupBox()
        st_lay = QVBoxLayout(self.storage_group)
        st_lay.setContentsMargins(8, 8, 8, 8)
        st_lay.setSpacing(6)
        self.storage_summary_label = QLabel("")
        self.storage_summary_label.setProperty("class", "muted")
        self.storage_summary_label.setWordWrap(True)

        st_btns = QHBoxLayout()
        st_btns.setSpacing(6)
        self.clean_temp_btn = QPushButton()
        self.clean_temp_btn.clicked.connect(self._clean_temp)
        self.refresh_st_btn = QPushButton()
        self.refresh_st_btn.clicked.connect(self.refresh_storage)
        st_btns.addWidget(self.clean_temp_btn)
        st_btns.addWidget(self.refresh_st_btn)
        st_btns.addStretch()

        st_lay.addWidget(self.storage_summary_label)
        st_lay.addLayout(st_btns)
        root.addWidget(self.storage_group)

        self.donate_card = DonateCard(lang=self.container.config.language, parent=self)
        root.addWidget(self.donate_card)
        root.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll)
        self.load_from_config()
        self.retranslate_ui(self.container.config.language)

    def _lang(self) -> str:
        return normalize_language(self.container.config.language)

    def _on_cafe_toggled(self, checked: bool) -> None:
        if checked:
            self.max_devices_spin.setValue(1)
            self.ttl_spin.setValue(60)
            self.approval_chk.setChecked(True)
            self.idle_timeout_spin.setValue(30)
        else:
            self.max_devices_spin.setValue(2)
            self.ttl_spin.setValue(90)
            self.idle_timeout_spin.setValue(0)

    def retranslate_ui(self, lang: str) -> None:
        code = normalize_language(lang)
        self.sec_group.setTitle(tr(code, "set.sec.title"))
        self.cafe_mode_chk.setText(tr(code, "set.sec.cafe_chk"))
        self.cafe_hint_lbl.setText(tr(code, "set.sec.cafe_hint"))
        for lbl, key in self._sec_labels:
            lbl.setText(tr(code, key))
        self.approval_chk.setText(tr(code, "set.sec.approval_chk"))
        self.idle_timeout_spin.setSpecialValueText(tr(code, "set.sec.idle_disabled"))
        self.idle_timeout_spin.setSuffix(tr(code, "set.sec.idle_suffix"))
        self.ttl_spin.setSuffix(tr(code, "set.net.ttl_sec_suffix"))
        self.sec_save_btn.setText(tr(code, "set.net.btn.save"))

        self.net_group.setTitle(tr(code, "set.net.title"))
        for lbl, key in self._form_labels:
            lbl.setText(tr(code, key))

        self.lang_combo.setItemText(0, tr(code, "set.net.lang.vi"))
        self.lang_combo.setItemText(1, tr(code, "set.net.lang.en"))

        self.browse_btn.setText(tr(code, "common.browse"))
        self.open_dir_btn.setText(tr(code, "common.open"))
        self.photos_browse_btn.setText(tr(code, "common.browse"))
        self.photos_reset_btn.setText(tr(code, "common.reset"))
        self.photos_dir_edit.setPlaceholderText(tr(code, "set.net.photos_ph"))
        self.mdns_hostname_edit.setPlaceholderText(tr(code, "set.net.mdns_ph"))
        self.max_size_spin.setSpecialValueText(tr(code, "set.net.max_size_unlimited"))

        self.quality_combo.setItemText(0, tr(code, "set.net.quality.orig"))
        self.quality_combo.setItemText(1, tr(code, "set.net.quality.opt"))

        self.mdns_chk.setText(tr(code, "set.net.chk.mdns"))
        self.autostart_chk.setText(tr(code, "set.net.chk.autostart"))
        self.minimized_chk.setText(tr(code, "set.net.chk.minimized"))
        self.notify_chk.setText(tr(code, "set.net.chk.notif"))
        self.firewall_btn.setText(tr(code, "set.net.btn.firewall"))
        self.save_btn.setText(tr(code, "set.net.btn.save"))

        self.push_group.setTitle(tr(code, "set.push.title"))
        self.push_notify_chk.setText(tr(code, "set.push.chk"))
        self.push_topic_lbl.setText(tr(code, "set.push.topic"))
        self.push_topic_edit.setPlaceholderText(tr(code, "set.push.placeholder"))
        self.gen_topic_btn.setText(tr(code, "set.push.btn.gen"))
        self.copy_topic_btn.setText(tr(code, "set.push.btn.copy"))
        if self.test_push_btn.isEnabled():
            self.test_push_btn.setText(tr(code, "set.push.btn.test"))
        else:
            self.test_push_btn.setText(tr(code, "set.push.btn.sending"))
        self.push_guide.setText(tr(code, "set.push.guide"))
        self.push_save_btn.setText(tr(code, "set.net.btn.save"))

        self.storage_group.setTitle(tr(code, "set.storage.title"))
        self.clean_temp_btn.setText(tr(code, "set.storage.btn.clean"))
        self.refresh_st_btn.setText(tr(code, "set.storage.btn.refresh"))

        self.donate_card.retranslate_ui(code)
        self.load_from_config()

    def load_from_config(self) -> None:
        cfg = self.container.config
        lang_code = normalize_language(cfg.language)
        l_idx = self.lang_combo.findData(lang_code)
        self.lang_combo.setCurrentIndex(l_idx if l_idx >= 0 else 0)

        self.cafe_mode_chk.blockSignals(True)
        self.cafe_mode_chk.setChecked(cfg.cafe_mode)
        self.cafe_mode_chk.blockSignals(False)
        self.max_devices_spin.setValue(cfg.max_paired_devices)
        self.ttl_spin.setValue(max(30, min(1800, cfg.pairing_ttl_seconds)))
        self.approval_chk.setChecked(cfg.require_pairing_approval)
        self.idle_timeout_spin.setValue(cfg.idle_timeout_minutes)

        self.server_name_edit.setText(cfg.server_name)
        self.mdns_hostname_edit.setText(cfg.mdns_hostname)
        self.mdns_chk.setChecked(cfg.mdns_enabled)
        self.save_dir_edit.setText(str(cfg.received_dir))
        self.photos_dir_edit.setText(str(cfg.photos_dir) if cfg.photos_dir else "")
        self.port_spin.setValue(cfg.port)
        self.max_size_spin.setValue(cfg.max_file_size_mb)
        self.concurrency_spin.setValue(cfg.max_concurrent_uploads)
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
        self.iface_combo.addItem(tr(lang_code, "set.net.iface_auto"), "auto")
        for item in list_lan_ipv4_addresses():
            label = f"{item['interface']} — {item['ip']}"
            if item["is_primary"] == "true":
                label += tr(lang_code, "set.net.iface_primary")
            self.iface_combo.addItem(label, item["ip"])

        idx = self.iface_combo.findData(cfg.preferred_interface)
        self.iface_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.refresh_storage()

    def refresh_storage(self) -> None:
        lang = self._lang()
        st = self.container.file_manager.get_storage_summary()
        self.storage_summary_label.setText(
            tr(
                lang,
                "set.storage.summary",
                save_dir=st["save_directory"],
                photos_dir=st["photos_directory"],
                p_cnt=st["photos_count"],
                p_bytes=format_bytes(int(st["photos_bytes"])),
                v_cnt=st["videos_count"],
                v_bytes=format_bytes(int(st["videos_bytes"])),
                f_cnt=st["files_count"],
                f_bytes=format_bytes(int(st["files_bytes"])),
                t_cnt=st["temp_count"],
                t_bytes=format_bytes(int(st["temp_bytes"])),
                free_bytes=format_bytes(int(st["disk_free_bytes"])),
            )
        )

    def _browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, tr(self._lang(), "set.net.dialog.save_dir"), self.save_dir_edit.text().strip()
        )
        if chosen:
            self.save_dir_edit.setText(chosen)

    def _browse_photos_dir(self) -> None:
        start = self.photos_dir_edit.text().strip() or str(
            self.container.file_manager.get_category_dir("photos")
        )
        chosen = QFileDialog.getExistingDirectory(
            self, tr(self._lang(), "set.net.dialog.photos_dir"), start
        )
        if chosen:
            self.photos_dir_edit.setText(chosen)

    def _open_save_dir(self) -> None:
        target = Path(self.save_dir_edit.text().strip() or self.container.config.received_dir)
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(target)])

    def _refresh_firewall_status(self) -> None:
        lang = self._lang()
        port = int(self.port_spin.value())
        if check_windows_firewall_rule(port):
            self.firewall_status_label.setText(tr(lang, "set.net.fw_allowed", port=port))
        else:
            self.firewall_status_label.setText(tr(lang, "set.net.fw_missing", port=port))

    def _configure_firewall(self) -> None:
        lang = self._lang()
        port = int(self.port_spin.value())
        ok, msg = configure_windows_firewall(port, allow_uac_prompt=True)
        self._refresh_firewall_status()
        if ok:
            QMessageBox.information(self, tr(lang, "set.msg.fw_title"), msg)
        else:
            QMessageBox.warning(self, tr(lang, "set.msg.fw_title"), msg)

    def _clean_temp(self) -> None:
        lang = self._lang()
        removed = self.container.file_manager.cleanup_stale_temp_files(max_age_seconds=0)
        self.refresh_storage()
        QMessageBox.information(
            self,
            tr(lang, "set.msg.clean_title"),
            tr(lang, "set.msg.clean_body", removed=removed),
        )

    def _update_push_topic_hint(self) -> None:
        lang = self._lang()
        topic_name = extract_ntfy_topic_name(self.push_topic_edit.text())
        if topic_name:
            self.push_topic_name_label.setText(tr(lang, "set.push.hint_set", topic=topic_name))
        else:
            self.push_topic_name_label.setText(tr(lang, "set.push.hint_none"))

    def _generate_random_push_topic(self) -> None:
        self.push_topic_edit.setText(generate_random_ntfy_topic_url())
        self.push_notify_chk.setChecked(True)

    def _copy_push_topic(self) -> None:
        lang = self._lang()
        topic_name = extract_ntfy_topic_name(self.push_topic_edit.text()) or self.push_topic_edit.text().strip()
        if not topic_name:
            QMessageBox.information(
                self,
                tr(lang, "set.msg.push_topic_title"),
                tr(lang, "set.msg.push_topic_empty"),
            )
            return
        QGuiApplication.clipboard().setText(topic_name)
        QMessageBox.information(
            self,
            tr(lang, "set.msg.push_copied_title"),
            tr(lang, "set.msg.push_copied_body", topic=topic_name),
        )

    def _send_test_push(self) -> None:
        lang = self._lang()
        raw_url = self.push_topic_edit.text().strip()
        try:
            cleaned = validate_push_topic_url(raw_url)
        except ValueError as exc:
            QMessageBox.warning(self, tr(lang, "set.msg.push_invalid_title"), str(exc))
            return
        if not cleaned:
            QMessageBox.warning(
                self,
                tr(lang, "set.msg.push_missing_title"),
                tr(lang, "set.msg.push_missing_body"),
            )
            return

        self.test_push_btn.setEnabled(False)
        self.test_push_btn.setText(tr(lang, "set.push.btn.sending"))
        push_body = tr(lang, "set.msg.push_test_body")

        def _work() -> None:
            ok, msg = send_push_notification(
                topic_url=cleaned,
                body=push_body,
                title="DLD QuickDrop",
                priority="high",
            )
            self._push_bridge.finished.emit(ok, msg)

        threading.Thread(target=_work, daemon=True).start()

    def _on_push_test_finished(self, ok: bool, msg: str) -> None:
        lang = self._lang()
        self.test_push_btn.setEnabled(True)
        self.test_push_btn.setText(tr(lang, "set.push.btn.test"))
        if ok:
            QMessageBox.information(self, tr(lang, "set.msg.push_ok_title"), msg)
        else:
            QMessageBox.warning(self, tr(lang, "set.msg.push_fail_title"), msg)

    def _save_settings(self) -> None:
        lang = self._lang()
        new_dir = self.save_dir_edit.text().strip()
        if not new_dir:
            QMessageBox.warning(
                self, tr(lang, "set.msg.invalid_dir_title"), tr(lang, "set.msg.invalid_dir_body")
            )
            return
        dir_path = Path(new_dir).expanduser().resolve()
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(
                self, tr(lang, "set.msg.dir_err_title"), tr(lang, "set.msg.dir_err_body", exc=exc)
            )
            return

        old_port = self.container.config.port
        new_port = int(self.port_spin.value())
        auto_start = self.autostart_chk.isChecked()
        start_min = self.minimized_chk.isChecked()

        try:
            validated_push_url = validate_push_topic_url(self.push_topic_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, tr(lang, "set.msg.push_invalid_title"), str(exc))
            return

        ok_reg, reg_err = set_windows_autostart(auto_start, start_min)
        if not ok_reg:
            QMessageBox.warning(
                self,
                tr(lang, "set.msg.autostart_warn_title"),
                tr(lang, "set.msg.autostart_warn_body", err=reg_err),
            )

        selected_lang = str(self.lang_combo.currentData() or self.container.config.language)
        updates = {
            "language": selected_lang,
            "cafe_mode": "true" if self.cafe_mode_chk.isChecked() else "false",
            "max_paired_devices": str(int(self.max_devices_spin.value())),
            "pairing_ttl_seconds": str(int(self.ttl_spin.value())),
            "require_pairing_approval": "true" if self.approval_chk.isChecked() else "false",
            "idle_timeout_minutes": str(int(self.idle_timeout_spin.value())),
            "save_directory": str(dir_path),
            "photos_directory": "",
            "port": str(new_port),
            "max_file_size_mb": str(self.max_size_spin.value()),
            "max_concurrent_uploads": str(self.concurrency_spin.value()),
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
                QMessageBox.critical(
                    self,
                    tr(lang, "set.msg.pdir_err_title"),
                    tr(lang, "set.msg.pdir_err_body", exc=exc),
                )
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
        applied_lang = self._lang()
        QMessageBox.information(
            self, tr(applied_lang, "set.msg.saved_title"), tr(applied_lang, "set.msg.saved_body")
        )
