"""Dashboard view: Receiver status, quick Photos folder picker, QR Pairing, KPIs, and Recent Transfers."""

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
from app.core.network import resolve_advertised_ip
from desktop.ui.formatters import format_bytes, format_timestamp


class DashboardView(QWidget):
    """Main status, quick folder picker, and QR pairing dashboard."""

    toggle_server_requested = Signal()
    folder_changed = Signal()
    quality_changed = Signal()

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._current_expires_at: datetime | None = None
        self._current_code: str = ""
        self._code_visible: bool = False
        self._setup_url: str = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Status Card
        status_card = QFrame()
        status_card.setProperty("class", "card")
        status_layout = QHBoxLayout(status_card)
        status_layout.setContentsMargins(14, 12, 14, 12)

        left_status = QVBoxLayout()
        title_row = QHBoxLayout()
        self.status_pill = QLabel("Receiver Offline")
        self.status_pill.setProperty("class", "pillOffline")
        self.endpoint_label = QLabel("—")
        self.endpoint_label.setStyleSheet("font-size: 14px; font-weight: 700; background: transparent;")
        self.endpoint_label.setWordWrap(True)
        title_row.addWidget(self.status_pill)
        title_row.addWidget(self.endpoint_label, 1)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #FCA5A5; background: transparent;")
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
        root.addWidget(status_card)

        # Quick Photos Save Folder Card
        folder_card = QFrame()
        folder_card.setProperty("class", "card")
        folder_layout = QHBoxLayout(folder_card)
        folder_layout.setContentsMargins(14, 10, 14, 10)
        folder_layout.setSpacing(10)

        folder_info = QVBoxLayout()
        folder_info.setSpacing(2)
        folder_title = QLabel("Photos Save Folder")
        folder_title.setStyleSheet("font-weight: 700; background: transparent;")
        self.photos_folder_label = QLabel("")
        self.photos_folder_label.setProperty("class", "muted")
        self.photos_folder_label.setWordWrap(True)
        folder_info.addWidget(folder_title)
        folder_info.addWidget(self.photos_folder_label)

        self.choose_photos_btn = QPushButton("Choose Photos Folder")
        self.choose_photos_btn.setProperty("class", "primaryBtn")
        self.choose_photos_btn.clicked.connect(self._choose_photos_folder)
        self.open_photos_btn = QPushButton("Open Folder")
        self.open_photos_btn.clicked.connect(self._open_photos_folder)

        folder_layout.addLayout(folder_info, 1)
        folder_layout.addWidget(self.choose_photos_btn)
        folder_layout.addWidget(self.open_photos_btn)
        root.addWidget(folder_card)

        # Quick Default Quality Mode Card
        quality_card = QFrame()
        quality_card.setProperty("class", "card")
        quality_lay = QHBoxLayout(quality_card)
        quality_lay.setContentsMargins(14, 10, 14, 10)
        quality_lay.setSpacing(10)

        q_info = QVBoxLayout()
        q_info.setSpacing(2)
        q_title = QLabel("Default Transfer Quality (Shortcuts & Transfers)")
        q_title.setStyleSheet("font-weight: 700; background: transparent;")
        q_sub = QLabel("Original preserves exact bytes; Optimized HD reduces large photos ~65–75%.")
        q_sub.setProperty("class", "muted")
        q_info.addWidget(q_title)
        q_info.addWidget(q_sub)

        self.quality_combo = QComboBox()
        self.quality_combo.addItem("Original Quality", "original")
        self.quality_combo.addItem("Optimized HD (Save MB)", "optimized")
        self.quality_combo.currentIndexChanged.connect(self._on_quality_combo_changed)

        quality_lay.addLayout(q_info, 1)
        quality_lay.addWidget(self.quality_combo)
        root.addWidget(quality_card)

        # KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.kpi_devices_val = self._make_kpi_card(kpi_row, "Connected Devices")
        self.kpi_today_val = self._make_kpi_card(kpi_row, "Files Received Today")
        self.kpi_storage_val = self._make_kpi_card(kpi_row, "Total Storage Received")
        root.addLayout(kpi_row)

        # Middle split: QR Pairing + Recent Transfers
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        # Pairing Card (compact width so it fits nicely on scaled laptops)
        qr_card = QFrame()
        qr_card.setProperty("class", "card")
        qr_card.setMinimumWidth(260)
        qr_card.setMaximumWidth(295)
        qr_layout = QVBoxLayout(qr_card)
        qr_layout.setContentsMargins(14, 14, 14, 14)
        qr_layout.setSpacing(8)

        qr_title = QLabel("iPhone QR Pairing")
        qr_title.setProperty("class", "cardTitle")
        qr_sub = QLabel("Scan with iPhone Camera to pair & set up Share Sheet.")
        qr_sub.setProperty("class", "muted")
        qr_sub.setWordWrap(True)

        self.qr_image_label = QLabel()
        self.qr_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_image_label.setFixedSize(196, 196)
        self.qr_image_label.setStyleSheet(
            "background-color: #F8FAFC; border-radius: 10px; padding: 6px;"
        )

        self.qr_countdown_label = QLabel("Expires in —")
        self.qr_countdown_label.setProperty("class", "muted")
        self.qr_countdown_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        code_row = QHBoxLayout()
        self.code_label = QLabel("Code: ••••••••")
        self.code_label.setProperty("class", "muted")
        self.reveal_code_btn = QPushButton("Show")
        self.reveal_code_btn.clicked.connect(self._toggle_code_visibility)
        self.copy_code_btn = QPushButton("Copy")
        self.copy_code_btn.clicked.connect(self._copy_code)
        code_row.addWidget(self.code_label, 1)
        code_row.addWidget(self.reveal_code_btn)
        code_row.addWidget(self.copy_code_btn)

        self.new_qr_btn = QPushButton("Generate New QR")
        self.new_qr_btn.setProperty("class", "primaryBtn")
        self.new_qr_btn.clicked.connect(self.generate_new_qr)

        push_tip = QLabel(
            "Tip: Enable ntfy Push Alerts in Settings to notify your iPhone when sending files."
        )
        push_tip.setProperty("class", "muted")
        push_tip.setWordWrap(True)

        qr_layout.addWidget(qr_title)
        qr_layout.addWidget(qr_sub)
        qr_layout.addWidget(self.qr_image_label, 0, Qt.AlignmentFlag.AlignCenter)
        qr_layout.addWidget(self.qr_countdown_label)
        qr_layout.addLayout(code_row)
        qr_layout.addWidget(self.new_qr_btn)
        qr_layout.addWidget(push_tip)
        qr_layout.addStretch()

        # Recent Transfers Card
        recent_card = QFrame()
        recent_card.setProperty("class", "card")
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(14, 14, 14, 14)
        recent_layout.setSpacing(8)

        recent_title = QLabel("Recent Transfers")
        recent_title.setProperty("class", "cardTitle")
        recent_layout.addWidget(recent_title)

        self.recent_table = QTableWidget(0, 5)
        self.recent_table.setHorizontalHeaderLabels(["File", "Category", "Size", "Device", "Time"])
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.recent_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.recent_table.setAlternatingRowColors(True)
        self.recent_table.setMinimumHeight(220)
        header = self.recent_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        recent_layout.addWidget(self.recent_table, 1)

        mid_row.addWidget(qr_card)
        mid_row.addWidget(recent_card, 1)
        root.addLayout(mid_row, 1)

        scroll.setWidget(body)
        outer.addWidget(scroll)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._update_countdown)
        self._countdown_timer.start()

        self.refresh()
        self.ensure_qr_present()

    def _make_kpi_card(self, parent_layout: QHBoxLayout, label_text: str) -> QLabel:
        card = QFrame()
        card.setProperty("class", "card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lbl = QLabel(label_text)
        lbl.setProperty("class", "muted")
        val = QLabel("0")
        val.setProperty("class", "kpiValue")
        lay.addWidget(lbl)
        lay.addWidget(val)
        parent_layout.addWidget(card)
        return val

    def _choose_photos_folder(self) -> None:
        current = str(self.container.file_manager.get_category_dir("photos"))
        chosen = QFileDialog.getExistingDirectory(self, "Choose Folder for Saving Photos", current)
        if not chosen:
            return
        folder = Path(chosen).expanduser().resolve()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Folder Error", f"Cannot use folder:\n{exc}")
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
        ip = resolve_advertised_ip(self.container.config.preferred_interface)
        port = self.container.config.port
        base_url = self.container.pairing_service.get_base_url()
        mdns_tag = (
            f"mDNS: {self.container.mdns.active_hostname}"
            if self.container.mdns.is_active and self.container.mdns.active_hostname
            else "IP Mode"
        )
        self.endpoint_label.setText(f"{base_url}  ·  Fallback IP: {ip}:{port}  ({mdns_tag})")

        if running:
            self.status_pill.setText("Receiver Online")
            self.status_pill.setProperty("class", "pillOnline")
            self.toggle_btn.setText("Stop Receiver")
        else:
            self.status_pill.setText("Receiver Offline")
            self.status_pill.setProperty("class", "pillOffline")
            self.toggle_btn.setText("Start Receiver")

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
        session = self.container.pairing_service.create_session()
        self._apply_qr_session(session)

    def _apply_qr_session(self, session: dict) -> None:
        setup_url = session.get("setup_url") or ""
        self._setup_url = setup_url
        self._current_code = session.get("code") or ""
        self._code_visible = False
        self.reveal_code_btn.setText("Show")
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
        self.qr_image_label.setPixmap(
            pix.scaled(
                184,
                184,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self._update_countdown()

    def _render_code_label(self) -> None:
        if not self._current_code:
            self.code_label.setText("Code: —")
        elif self._code_visible:
            self.code_label.setText(f"Code: {self._current_code}")
        else:
            self.code_label.setText(f"Code: {self._current_code[:6]}••••••")

    def _toggle_code_visibility(self) -> None:
        self._code_visible = not self._code_visible
        self.reveal_code_btn.setText("Hide" if self._code_visible else "Show")
        self._render_code_label()

    def _copy_code(self) -> None:
        if self._current_code:
            QGuiApplication.clipboard().setText(self._current_code)

    def _copy_base_url(self) -> None:
        url = self.container.pairing_service.get_base_url()
        QGuiApplication.clipboard().setText(url)

    def _update_countdown(self) -> None:
        if self._current_expires_at is None:
            self.qr_countdown_label.setText("No active pairing QR")
            return
        remaining = int((self._current_expires_at - datetime.now(timezone.utc)).total_seconds())
        if remaining <= 0:
            self.qr_countdown_label.setText("QR expired — click Generate New QR")
            self._current_expires_at = None
        else:
            mins, secs = divmod(remaining, 60)
            self.qr_countdown_label.setText(f"Expires in {mins:02d}:{secs:02d}")

    def refresh(self) -> None:
        self.photos_folder_label.setText(str(self.container.file_manager.get_category_dir("photos")))
        self.quality_combo.blockSignals(True)
        q_idx = self.quality_combo.findData(self.container.config.default_quality_mode)
        self.quality_combo.setCurrentIndex(q_idx if q_idx >= 0 else 0)
        self.quality_combo.blockSignals(False)

        stats = self.container.repo.get_dashboard_stats()
        self.kpi_devices_val.setText(str(stats["connected_devices"]))
        self.kpi_today_val.setText(str(stats["files_today"]))
        self.kpi_storage_val.setText(format_bytes(stats["total_bytes"]))

        items, _ = self.container.repo.query_files(limit=8, offset=0)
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
            self.recent_table.setItem(row_idx, 1, QTableWidgetItem(item["category"].capitalize()))
            self.recent_table.setItem(row_idx, 2, QTableWidgetItem(size_txt))
            self.recent_table.setItem(row_idx, 3, QTableWidgetItem(item.get("device_name") or "—"))
            self.recent_table.setItem(row_idx, 4, QTableWidgetItem(format_timestamp(item["received_at"])))
