"""Classic Windows Desktop Dashboard: Server status, quick Photos/quality bar, QR Pairing, KPIs, and Recent Grid."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.api.deps import AppContainer
from app.core.i18n import normalize_language, tr, tr_category
from app.core.network import resolve_advertised_ip
from desktop.ui.formatters import format_bytes, format_timestamp


class DashboardView(QWidget):
    """Main status, quick folder picker, and one-time QR pairing dashboard."""

    toggle_server_requested = Signal()
    folder_changed = Signal()
    quality_changed = Signal()

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._current_expires_at: datetime | None = None
        self._current_code: str = ""
        self._qr_used: bool = False
        self._code_visible: bool = False
        self._setup_url: str = ""
        self._server_running: bool = False
        self._server_error: str | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Server Connection GroupBox
        self.server_group = QGroupBox()
        status_layout = QHBoxLayout(self.server_group)
        status_layout.setContentsMargins(8, 8, 8, 6)
        status_layout.setSpacing(8)

        left_status = QVBoxLayout()
        left_status.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.status_pill = QLabel("Receiver Offline")
        self.status_pill.setProperty("class", "pillOffline")
        self.endpoint_label = QLabel("—")
        self.endpoint_label.setStyleSheet("font-size: 12px; font-weight: 700; color: #111111; background: transparent;")
        self.endpoint_label.setWordWrap(True)
        title_row.addWidget(self.status_pill)
        title_row.addWidget(self.endpoint_label, 1)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #B91C1C; font-weight: 600; background: transparent;")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        left_status.addLayout(title_row)
        left_status.addWidget(self.error_label)

        self.copy_ip_btn = QPushButton("Copy URL")
        self.copy_ip_btn.clicked.connect(self._copy_base_url)
        self.toggle_btn = QPushButton("Stop Receiver")
        self.toggle_btn.setProperty("class", "primaryBtn")
        self.toggle_btn.clicked.connect(self.toggle_server_requested.emit)

        status_layout.addLayout(left_status, 1)
        status_layout.addWidget(self.copy_ip_btn)
        status_layout.addWidget(self.toggle_btn)
        root.addWidget(self.server_group)

        # Compact Photos Folder & Default Quality GroupBox
        self.quick_group = QGroupBox()
        quick_lay = QVBoxLayout(self.quick_group)
        quick_lay.setContentsMargins(8, 8, 8, 6)
        quick_lay.setSpacing(6)

        folder_layout = QHBoxLayout()
        folder_layout.setSpacing(8)
        self.folder_title = QLabel()
        self.folder_title.setStyleSheet("font-weight: 700; color: #111111; background: transparent;")
        self.photos_folder_label = QLabel("")
        self.photos_folder_label.setProperty("class", "muted")
        self.photos_folder_label.setWordWrap(True)
        self.choose_photos_btn = QPushButton()
        self.choose_photos_btn.clicked.connect(self._choose_photos_folder)
        self.open_photos_btn = QPushButton()
        self.open_photos_btn.clicked.connect(self._open_photos_folder)

        folder_layout.addWidget(self.folder_title)
        folder_layout.addWidget(self.photos_folder_label, 1)
        folder_layout.addWidget(self.choose_photos_btn)
        folder_layout.addWidget(self.open_photos_btn)
        quick_lay.addLayout(folder_layout)

        quality_lay = QHBoxLayout()
        quality_lay.setSpacing(8)
        self.q_title = QLabel()
        self.q_title.setStyleSheet("font-weight: 700; color: #111111; background: transparent;")
        self.q_sub = QLabel()
        self.q_sub.setProperty("class", "muted")
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("", "original")
        self.quality_combo.addItem("", "optimized")
        self.quality_combo.currentIndexChanged.connect(self._on_quality_combo_changed)

        quality_lay.addWidget(self.q_title)
        quality_lay.addWidget(self.q_sub, 1)
        quality_lay.addWidget(self.quality_combo)
        quick_lay.addLayout(quality_lay)
        root.addWidget(self.quick_group)

        # KPI Strip GroupBox
        self.kpi_group = QGroupBox()
        kpi_row = QHBoxLayout(self.kpi_group)
        kpi_row.setContentsMargins(8, 8, 8, 6)
        kpi_row.setSpacing(8)
        self.kpi_devices_lbl, self.kpi_devices_val = self._make_kpi_card(kpi_row, "")
        self.kpi_today_lbl, self.kpi_today_val = self._make_kpi_card(kpi_row, "")
        self.kpi_storage_lbl, self.kpi_storage_val = self._make_kpi_card(kpi_row, "")
        root.addWidget(self.kpi_group)

        # Middle split: One-Time QR Pairing + Recent Transfers DataGrid
        mid_row = QHBoxLayout()
        mid_row.setSpacing(8)

        # Pairing GroupBox
        self.qr_group = QGroupBox()
        self.qr_group.setMinimumWidth(250)
        self.qr_group.setMaximumWidth(285)
        qr_layout = QVBoxLayout(self.qr_group)
        qr_layout.setContentsMargins(8, 8, 8, 8)
        qr_layout.setSpacing(6)

        self.qr_sub = QLabel()
        self.qr_sub.setProperty("class", "muted")
        self.qr_sub.setWordWrap(True)

        self.qr_image_label = QLabel()
        self.qr_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_image_label.setFixedSize(192, 192)
        self.qr_image_label.setWordWrap(True)
        self.qr_image_label.setStyleSheet(
            "background-color: #FFFFFF; border: 1px solid #828790; border-radius: 0px; padding: 4px; color: #555555;"
        )

        self.qr_countdown_label = QLabel()
        self.qr_countdown_label.setProperty("class", "muted")
        self.qr_countdown_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        code_row = QHBoxLayout()
        code_row.setSpacing(4)
        self.code_label = QLabel()
        self.code_label.setProperty("class", "muted")
        self.reveal_code_btn = QPushButton()
        self.reveal_code_btn.clicked.connect(self._toggle_code_visibility)
        self.copy_code_btn = QPushButton()
        self.copy_code_btn.clicked.connect(self._copy_code)
        code_row.addWidget(self.code_label, 1)
        code_row.addWidget(self.reveal_code_btn)
        code_row.addWidget(self.copy_code_btn)

        self.new_qr_btn = QPushButton()
        self.new_qr_btn.setProperty("class", "primaryBtn")
        self.new_qr_btn.clicked.connect(self.generate_new_qr)

        self.push_tip = QLabel()
        self.push_tip.setProperty("class", "muted")
        self.push_tip.setWordWrap(True)

        qr_layout.addWidget(self.qr_sub)
        qr_layout.addWidget(self.qr_image_label, 0, Qt.AlignmentFlag.AlignCenter)
        qr_layout.addWidget(self.qr_countdown_label)
        qr_layout.addLayout(code_row)
        qr_layout.addWidget(self.new_qr_btn)
        qr_layout.addWidget(self.push_tip)
        qr_layout.addStretch()

        # Recent Transfers GroupBox + DataGrid
        self.recent_group = QGroupBox()
        recent_layout = QVBoxLayout(self.recent_group)
        recent_layout.setContentsMargins(8, 8, 8, 8)
        recent_layout.setSpacing(6)

        self.recent_table = QTableWidget(0, 5)
        self.recent_table.setHorizontalHeaderLabels(["File", "Category", "Size", "Device", "Time"])
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.verticalHeader().setDefaultSectionSize(25)
        self.recent_table.setShowGrid(True)
        self.recent_table.setSortingEnabled(True)
        self.recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.recent_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.recent_table.setAlternatingRowColors(True)
        self.recent_table.setMinimumHeight(200)
        header = self.recent_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        recent_layout.addWidget(self.recent_table, 1)

        mid_row.addWidget(self.qr_group)
        mid_row.addWidget(self.recent_group, 1)
        root.addLayout(mid_row, 1)

        scroll.setWidget(body)
        outer.addWidget(scroll)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._update_countdown)
        self._countdown_timer.start()

        self.retranslate_ui(self.container.config.language)
        self.ensure_qr_present()

    def _lang(self) -> str:
        return normalize_language(self.container.config.language)

    def retranslate_ui(self, lang: str) -> None:
        code = normalize_language(lang)
        self.server_group.setTitle(tr(code, "dash.group.server"))
        self.quick_group.setTitle(tr(code, "dash.group.storage"))
        self.kpi_group.setTitle(tr(code, "dash.group.stats"))
        self.qr_group.setTitle(tr(code, "dash.group.qr"))
        self.recent_group.setTitle(tr(code, "dash.group.recent"))

        self.copy_ip_btn.setText(tr(code, "dash.status.copy_url"))
        self.folder_title.setText(tr(code, "dash.folder.title") + ":")
        self.choose_photos_btn.setText(tr(code, "dash.folder.choose_btn"))
        self.open_photos_btn.setText(tr(code, "dash.folder.open_btn"))
        self.q_title.setText(tr(code, "dash.quality.title") + ":")
        self.q_sub.setText(tr(code, "dash.quality.sub"))

        self.quality_combo.blockSignals(True)
        self.quality_combo.setItemText(0, tr(code, "dash.quality.original"))
        self.quality_combo.setItemText(1, tr(code, "dash.quality.optimized"))
        self.quality_combo.blockSignals(False)

        self.kpi_devices_lbl.setText(tr(code, "dash.kpi.devices"))
        self.kpi_today_lbl.setText(tr(code, "dash.kpi.today"))
        self.kpi_storage_lbl.setText(tr(code, "dash.kpi.storage"))

        self.qr_sub.setText(tr(code, "dash.qr.sub"))
        self.reveal_code_btn.setText(
            tr(code, "common.hide" if self._code_visible else "common.show")
        )
        self.copy_code_btn.setText(tr(code, "common.copy"))
        self.new_qr_btn.setText(tr(code, "dash.qr.btn_new"))
        self.push_tip.setText(tr(code, "dash.qr.push_tip"))

        self.recent_table.setHorizontalHeaderLabels(
            [
                tr(code, "dash.recent.col.file"),
                tr(code, "dash.recent.col.cat"),
                tr(code, "dash.recent.col.size"),
                tr(code, "dash.recent.col.device"),
                tr(code, "dash.recent.col.time"),
            ]
        )

        self._render_code_label()
        self._update_countdown()
        self.set_server_state(self._server_running, self._server_error)
        self.refresh()

    def _make_kpi_card(self, parent_layout: QHBoxLayout, label_text: str) -> tuple[QLabel, QLabel]:
        card = QFrame()
        card.setProperty("class", "card")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)
        lbl = QLabel(label_text)
        lbl.setProperty("class", "muted")
        val = QLabel("0")
        val.setProperty("class", "kpiValue")
        lay.addWidget(lbl, 1)
        lay.addWidget(val)
        parent_layout.addWidget(card)
        return lbl, val

    def _choose_photos_folder(self) -> None:
        lang = self._lang()
        current = str(self.container.file_manager.get_category_dir("photos"))
        chosen = QFileDialog.getExistingDirectory(self, tr(lang, "dash.folder.dialog_title"), current)
        if not chosen:
            return
        folder = Path(chosen).expanduser().resolve()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(
                self,
                tr(lang, "dash.folder.err_title"),
                tr(lang, "dash.folder.err_body", exc=exc),
            )
            return

        self.container.config.apply_settings_dict({"photos_directory": str(folder)})
        self.container.file_manager.ensure_storage_dirs()
        self.container.repo.set_settings(self.container.config.to_settings_dict())
        self.refresh()
        self.folder_changed.emit()

    def _open_photos_folder(self) -> None:
        target = self.container.file_manager.get_category_dir("photos")
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(target)])

    def _on_quality_combo_changed(self) -> None:
        selected = str(self.quality_combo.currentData() or "original")
        if selected != self.container.config.default_quality_mode:
            self.container.config.apply_settings_dict({"default_quality_mode": selected})
            self.container.repo.set_settings(self.container.config.to_settings_dict())
            self.quality_changed.emit()

    def set_server_state(self, running: bool, error: str | None = None) -> None:
        self._server_running = running
        self._server_error = error
        lang = self._lang()
        ip = resolve_advertised_ip(self.container.config.preferred_interface)
        port = self.container.config.port
        base_url = self.container.pairing_service.get_base_url()
        mdns_tag = (
            tr(lang, "dash.status.mdns_active", host=self.container.mdns.active_hostname)
            if self.container.mdns.is_active and self.container.mdns.active_hostname
            else tr(lang, "dash.status.mdns_ip")
        )
        self.endpoint_label.setText(
            tr(lang, "dash.status.endpoint", base_url=base_url, ip=ip, port=port, mdns_tag=mdns_tag)
        )

        if running:
            self.status_pill.setText(tr(lang, "dash.status.online_pill"))
            self.status_pill.setProperty("class", "pillOnline")
            self.toggle_btn.setText(tr(lang, "dash.status.stop_btn"))
        else:
            self.status_pill.setText(tr(lang, "dash.status.offline_pill"))
            self.status_pill.setProperty("class", "pillOffline")
            self.toggle_btn.setText(tr(lang, "dash.status.start_btn"))

        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

        if error:
            self.error_label.setText(error)
            self.error_label.show()
        else:
            self.error_label.hide()

    def ensure_qr_present(self) -> None:
        active = self.container.pairing_service.get_active_session_info()
        if not active or not active.get("setup_url"):
            self.generate_new_qr()
        else:
            self._apply_qr_session(active)

    def generate_new_qr(self) -> None:
        self._qr_used = False
        session = self.container.pairing_service.create_session()
        self._apply_qr_session(session)

    def mark_qr_used(self) -> None:
        """Immediately invalidate displayed 1-time QR on Windows after successful pairing."""
        self._qr_used = True
        self._setup_url = ""
        self._current_code = ""
        self._current_expires_at = None
        self.qr_image_label.setPixmap(QPixmap())
        self.qr_image_label.setText(tr(self._lang(), "dash.qr.used"))
        self._render_code_label()
        self._update_countdown()

    def _apply_qr_session(self, session: dict) -> None:
        self._qr_used = False
        setup_url = session.get("setup_url") or ""
        self._setup_url = setup_url
        self._current_code = session.get("code") or ""
        self._code_visible = False
        self.reveal_code_btn.setText(tr(self._lang(), "common.show"))
        self._render_code_label()

        expires_str = session.get("expires_at")
        if expires_str:
            try:
                self._current_expires_at = datetime.fromisoformat(expires_str)
            except ValueError:
                self._current_expires_at = None

        png_bytes = self.container.pairing_service.render_qr_png(setup_url)
        pix = QPixmap()
        pix.loadFromData(png_bytes, "PNG")
        self.qr_image_label.setText("")
        self.qr_image_label.setPixmap(
            pix.scaled(
                182,
                182,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self._update_countdown()

    def _render_code_label(self) -> None:
        lang = self._lang()
        if not self._current_code:
            self.code_label.setText(tr(lang, "dash.qr.code_prefix", code="—"))
        elif self._code_visible:
            self.code_label.setText(tr(lang, "dash.qr.code_prefix", code=self._current_code))
        else:
            self.code_label.setText(
                tr(lang, "dash.qr.code_prefix", code=f"{self._current_code[:6]}••••••")
            )

    def _toggle_code_visibility(self) -> None:
        self._code_visible = not self._code_visible
        self.reveal_code_btn.setText(tr(self._lang(), "common.hide" if self._code_visible else "common.show"))
        self._render_code_label()

    def _copy_code(self) -> None:
        if self._current_code:
            QGuiApplication.clipboard().setText(self._current_code)

    def _copy_base_url(self) -> None:
        url = self.container.pairing_service.get_base_url()
        QGuiApplication.clipboard().setText(url)

    def _update_countdown(self) -> None:
        lang = self._lang()
        if self._qr_used:
            self.qr_countdown_label.setText(tr(lang, "dash.qr.used"))
            self.qr_image_label.setText(tr(lang, "dash.qr.used"))
            return
        if self._current_expires_at is None:
            self.qr_countdown_label.setText(tr(lang, "dash.qr.none"))
            return
        remaining = int((self._current_expires_at - datetime.now(timezone.utc)).total_seconds())
        if remaining <= 0:
            self.qr_countdown_label.setText(tr(lang, "dash.qr.expired"))
            self._current_expires_at = None
        else:
            mins, secs = divmod(remaining, 60)
            self.qr_countdown_label.setText(tr(lang, "dash.qr.expires_in", mins=mins, secs=secs))

    def refresh(self) -> None:
        lang = self._lang()
        self.photos_folder_label.setText(str(self.container.file_manager.get_category_dir("photos")))
        self.quality_combo.blockSignals(True)
        q_idx = self.quality_combo.findData(self.container.config.default_quality_mode)
        self.quality_combo.setCurrentIndex(q_idx if q_idx >= 0 else 0)
        self.quality_combo.blockSignals(False)

        stats = self.container.repo.get_dashboard_stats()
        max_dev = 1 if self.container.config.cafe_mode else self.container.config.max_paired_devices
        self.kpi_devices_val.setText(f"{stats['connected_devices']} / {max_dev}")
        self.kpi_today_val.setText(str(stats["files_today"]))
        self.kpi_storage_val.setText(format_bytes(stats["total_bytes"]))

        items, _ = self.container.repo.query_files(limit=10, offset=0)
        self.recent_table.setSortingEnabled(False)
        self.recent_table.setRowCount(len(items))
        for row_idx, item in enumerate(items):
            dir_prefix = "[PC→iOS] " if item.get("direction") == "pc_to_iphone" else ""
            orig_b = int(item.get("original_size_bytes") or item["size_bytes"] or 0)
            final_b = int(item["size_bytes"] or 0)
            if item.get("quality_mode") == "optimized" and orig_b > final_b > 0:
                size_txt = f"{format_bytes(orig_b)}→{format_bytes(final_b)}"
            else:
                size_txt = format_bytes(final_b)

            self.recent_table.setItem(row_idx, 0, QTableWidgetItem(f"{dir_prefix}{item['stored_filename']}"))
            self.recent_table.setItem(row_idx, 1, QTableWidgetItem(tr_category(lang, item["category"])))
            self.recent_table.setItem(row_idx, 2, QTableWidgetItem(size_txt))
            self.recent_table.setItem(row_idx, 3, QTableWidgetItem(item.get("device_name") or "—"))
            self.recent_table.setItem(row_idx, 4, QTableWidgetItem(format_timestamp(item["received_at"])))
        self.recent_table.setSortingEnabled(True)
