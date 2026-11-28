"""Windows PC -> iPhone outbound transfer view with drag-and-drop, previews, and quality toggle."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.api.deps import AppContainer
from app.security.validator import CATEGORY_EXTENSIONS
from app.services.outbound_service import OutboundError
from desktop.ui.formatters import format_bytes, format_speed


class _SendWorkerBridge(QObject):
    succeeded = Signal(dict)
    failed = Signal(str)


class _DropZoneFrame(QFrame):
    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            "QFrame { border: 2px dashed #334155; border-radius: 12px; background-color: #0F172A; }"
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        paths: list[str] = []
        for url in event.mimeData().urls():
            if url.isLocalFile():
                p = Path(url.toLocalFile())
                if p.is_file():
                    paths.append(str(p))
        if paths:
            self.files_dropped.emit(paths)


class SendToIphoneView(QWidget):
    """Send files from Windows PC to a paired iPhone with Original vs. Optimized HD toggle."""

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._staged_paths: list[str] = []
        self._active_bars: dict[str, tuple[QProgressBar, QLabel]] = {}
        self._worker_busy = False

        self._worker_bridge = _SendWorkerBridge(self)
        self._worker_bridge.succeeded.connect(self._on_create_succeeded)
        self._worker_bridge.failed.connect(self._on_create_failed)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Target & Quality Card
        top_card = QFrame()
        top_card.setProperty("class", "card")
        top_lay = QVBoxLayout(top_card)
        top_lay.setContentsMargins(14, 14, 14, 14)
        top_lay.setSpacing(10)

        title = QLabel("Send Files to iPhone")
        title.setProperty("class", "cardTitle")
        top_lay.addWidget(title)

        target_row = QHBoxLayout()
        target_lbl = QLabel("Target iPhone:")
        target_lbl.setProperty("class", "muted")
        self.device_combo = QComboBox()
        refresh_dev_btn = QPushButton("Refresh Devices")
        refresh_dev_btn.clicked.connect(self.refresh_devices)
        target_row.addWidget(target_lbl)
        target_row.addWidget(self.device_combo, 1)
        target_row.addWidget(refresh_dev_btn)
        top_lay.addLayout(target_row)

        q_row = QHBoxLayout()
        q_lbl = QLabel("Image Quality:")
        q_lbl.setProperty("class", "muted")
        self.radio_original = QRadioButton("Original (Full Quality)")
        self.radio_optimized = QRadioButton("Optimized HD (Zalo-style, Save 65–75% MB)")
        if self.container.config.default_quality_mode == "optimized":
            self.radio_optimized.setChecked(True)
        else:
            self.radio_original.setChecked(True)
        q_row.addWidget(q_lbl)
        q_row.addWidget(self.radio_original)
        q_row.addWidget(self.radio_optimized)
        q_row.addStretch()
        top_lay.addLayout(q_row)
        root.addWidget(top_card)

        # Dropzone + Staged Files Card
        stage_card = QFrame()
        stage_card.setProperty("class", "card")
        stage_lay = QVBoxLayout(stage_card)
        stage_lay.setContentsMargins(14, 14, 14, 14)
        stage_lay.setSpacing(10)

        self.dropzone = _DropZoneFrame()
        self.dropzone.files_dropped.connect(self._add_paths)
        dz_lay = QVBoxLayout(self.dropzone)
        dz_lay.setContentsMargins(16, 18, 16, 18)
        dz_lay.setSpacing(6)
        dz_title = QLabel("Drag & Drop Photos, Videos, or Files Here")
        dz_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_title.setStyleSheet("font-size: 14px; font-weight: 700; border: none; background: transparent;")
        dz_sub = QLabel("Supports multi-file selection · Videos & documents are never altered")
        dz_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_sub.setProperty("class", "muted")
        dz_sub.setStyleSheet("border: none; background: transparent;")
        dz_lay.addWidget(dz_title)
        dz_lay.addWidget(dz_sub)
        stage_lay.addWidget(self.dropzone)

        btn_row = QHBoxLayout()
        self.select_btn = QPushButton("Select Files...")
        self.select_btn.clicked.connect(self._browse_files)
        self.clear_btn = QPushButton("Clear Selection")
        self.clear_btn.clicked.connect(self._clear_staged)
        self.staged_summary_label = QLabel("No files selected")
        self.staged_summary_label.setProperty("class", "muted")
        self.send_btn = QPushButton("Send to iPhone")
        self.send_btn.setProperty("class", "primaryBtn")
        self.send_btn.clicked.connect(self._start_send)

        btn_row.addWidget(self.select_btn)
        btn_row.addWidget(self.clear_btn)
        btn_row.addWidget(self.staged_summary_label, 1)
        btn_row.addWidget(self.send_btn)
        stage_lay.addLayout(btn_row)

        self.staged_table = QTableWidget(0, 4)
        self.staged_table.setHorizontalHeaderLabels(["File", "Category", "Original Size", "Remove"])
        self.staged_table.verticalHeader().setVisible(False)
        self.staged_table.verticalHeader().setDefaultSectionSize(44)
        self.staged_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.staged_table.setMinimumHeight(140)
        self.staged_table.setMaximumHeight(220)
        s_hdr = self.staged_table.horizontalHeader()
        s_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3):
            s_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        stage_lay.addWidget(self.staged_table)
        root.addWidget(stage_card)

        # Inline Ready Banner + Receive QR (replaces blocking popup)
        self.ready_card = QFrame()
        self.ready_card.setProperty("class", "card")
        self.ready_card.setStyleSheet(
            "QFrame.card { border: 1px solid #2563EB; background-color: rgba(37, 99, 235, 0.10); border-radius: 12px; }"
        )
        ready_lay = QHBoxLayout(self.ready_card)
        ready_lay.setContentsMargins(14, 12, 14, 12)
        ready_lay.setSpacing(12)

        self.ready_qr_label = QLabel()
        self.ready_qr_label.setFixedSize(110, 110)
        self.ready_qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ready_qr_label.setStyleSheet("background-color: #F8FAFC; border-radius: 8px; padding: 4px;")

        ready_text_col = QVBoxLayout()
        ready_text_col.setSpacing(4)
        self.ready_title_label = QLabel("Ready on iPhone")
        self.ready_title_label.setStyleSheet("font-size: 14px; font-weight: 700; background: transparent;")
        self.ready_desc_label = QLabel("")
        self.ready_desc_label.setProperty("class", "muted")
        self.ready_desc_label.setWordWrap(True)
        dismiss_btn = QPushButton("Hide")
        dismiss_btn.clicked.connect(self.ready_card.hide)
        ready_text_col.addWidget(self.ready_title_label)
        ready_text_col.addWidget(self.ready_desc_label)
        ready_text_col.addWidget(dismiss_btn, 0, Qt.AlignmentFlag.AlignLeft)

        ready_lay.addWidget(self.ready_qr_label)
        ready_lay.addLayout(ready_text_col, 1)
        self.ready_card.hide()
        root.addWidget(self.ready_card)

        # Outbound Transfers Status Card
        hist_card = QFrame()
        hist_card.setProperty("class", "card")
        hist_lay = QVBoxLayout(hist_card)
        hist_lay.setContentsMargins(14, 14, 14, 14)
        hist_lay.setSpacing(8)

        hist_hdr = QHBoxLayout()
        hist_title = QLabel("Outgoing Transfers (Windows → iPhone)")
        hist_title.setProperty("class", "cardTitle")
        refresh_hist_btn = QPushButton("Refresh")
        refresh_hist_btn.clicked.connect(self.refresh_transfers)
        hist_hdr.addWidget(hist_title)
        hist_hdr.addStretch()
        hist_hdr.addWidget(refresh_hist_btn)
        hist_lay.addLayout(hist_hdr)

        self.progress_container = QVBoxLayout()
        self.progress_container.setSpacing(6)
        hist_lay.addLayout(self.progress_container)

        self.outbound_table = QTableWidget(0, 6)
        self.outbound_table.setHorizontalHeaderLabels(
            ["Destination", "Files", "Quality", "Size (Orig → Sent)", "Status", "Action"]
        )
        self.outbound_table.verticalHeader().setVisible(False)
        self.outbound_table.verticalHeader().setDefaultSectionSize(40)
        self.outbound_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.outbound_table.setMinimumHeight(180)
        o_hdr = self.outbound_table.horizontalHeader()
        o_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        o_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4, 5):
            o_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hist_lay.addWidget(self.outbound_table)
        root.addWidget(hist_card, 1)

        scroll.setWidget(body)
        outer.addWidget(scroll)

        self.refresh_devices()
        self.refresh_transfers()

    def sync_default_quality(self) -> None:
        if self.container.config.default_quality_mode == "optimized":
            self.radio_optimized.setChecked(True)
        else:
            self.radio_original.setChecked(True)

    def refresh_devices(self) -> None:
        prev_id = self.device_combo.currentData()
        self.device_combo.clear()
        devices = [
            d
            for d in self.container.repo.list_devices()
            if int(d["is_revoked"]) == 0 and int(d["is_connected"]) == 1
        ]
        if not devices:
            self.device_combo.addItem("No connected paired iPhone (pair via QR first)", "")
            self.send_btn.setEnabled(False)
            return

        for d in devices:
            self.device_combo.addItem(f"{d['name']} ({d['last_ip'] or 'LAN'})", d["id"])
        idx = self.device_combo.findData(prev_id)
        self.device_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.send_btn.setEnabled(not self._worker_busy)

    def _browse_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Photos, Videos, or Files to Send to iPhone"
        )
        if files:
            self._add_paths(files)

    def _add_paths(self, paths: list[str]) -> None:
        existing = set(self._staged_paths)
        for p in paths:
            resolved = str(Path(p).resolve())
            if resolved not in existing and Path(resolved).is_file():
                self._staged_paths.append(resolved)
                existing.add(resolved)
        self._render_staged()

    def _clear_staged(self) -> None:
        self._staged_paths.clear()
        self._render_staged()

    def _remove_staged(self, path_str: str) -> None:
        self._staged_paths = [p for p in self._staged_paths if p != path_str]
        self._render_staged()

    def _render_staged(self) -> None:
        self.staged_table.setRowCount(len(self._staged_paths))
        total_bytes = 0
        for row_idx, path_str in enumerate(self._staged_paths):
            p = Path(path_str)
            size = p.stat().st_size if p.is_file() else 0
            total_bytes += size
            ext = p.suffix.lower()
            cat = "Files"
            if ext in CATEGORY_EXTENSIONS["photos"]:
                cat = "Photo"
            elif ext in CATEGORY_EXTENSIONS["videos"]:
                cat = "Video"

            name_item = QTableWidgetItem(p.name)
            if cat == "Photo" and p.is_file():
                pix = QPixmap(str(p))
                if not pix.isNull():
                    name_item.setIcon(QIcon(pix.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio)))
            self.staged_table.setItem(row_idx, 0, name_item)
            self.staged_table.setItem(row_idx, 1, QTableWidgetItem(cat))
            self.staged_table.setItem(row_idx, 2, QTableWidgetItem(format_bytes(size)))

            rm_btn = QPushButton("Remove")
            rm_btn.clicked.connect(lambda _c=False, ps=path_str: self._remove_staged(ps))
            self.staged_table.setCellWidget(row_idx, 3, rm_btn)

        if not self._staged_paths:
            self.staged_summary_label.setText("No files selected")
        else:
            self.staged_summary_label.setText(
                f"{len(self._staged_paths)} file(s) · {format_bytes(total_bytes)}"
            )

    def _start_send(self) -> None:
        device_id = str(self.device_combo.currentData() or "")
        if not device_id:
            QMessageBox.warning(self, "No Target Device", "Pair and connect an iPhone first.")
            return
        if not self._staged_paths:
            QMessageBox.warning(self, "No Files Selected", "Select or drop at least one file.")
            return

        quality_mode = "optimized" if self.radio_optimized.isChecked() else "original"
        paths_copy = list(self._staged_paths)

        self._worker_busy = True
        self.send_btn.setEnabled(False)
        self.send_btn.setText("Preparing...")

        def _work() -> None:
            try:
                tr = self.container.outbound_service.create_outbound_transfer(
                    device_id=device_id,
                    file_paths=paths_copy,
                    quality_mode=quality_mode,
                )
                self._worker_bridge.succeeded.emit(tr)
            except OutboundError as exc:
                self._worker_bridge.failed.emit(exc.message)
            except Exception as exc:
                self._worker_bridge.failed.emit(str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _on_create_succeeded(self, transfer: dict) -> None:
        self._worker_busy = False
        self.send_btn.setEnabled(True)
        self.send_btn.setText("Send to iPhone")
        self._clear_staged()
        self.refresh_transfers()

        base_url = self.container.pairing_service.get_base_url()
        receive_url = f"{base_url}/?receive={transfer['id']}"
        png_bytes = self.container.pairing_service.render_qr_png(receive_url)
        pix = QPixmap()
        pix.loadFromData(png_bytes, "PNG")
        self.ready_qr_label.setPixmap(
            pix.scaled(
                102,
                102,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.ready_title_label.setText(
            f"Ready for {transfer['destination_device']} ({transfer['total_files']} file)"
        )
        self.ready_desc_label.setText(
            "1-Tap: Run your 'Receive from PC' Shortcut (saves straight to Photos), "
            "tap 'Accept & Download' in Safari (auto-switches tab), or scan this QR with iPhone Camera."
        )
        self.ready_card.show()

    def _on_create_failed(self, msg: str) -> None:
        self._worker_busy = False
        self.send_btn.setEnabled(True)
        self.send_btn.setText("Send to iPhone")
        QMessageBox.critical(self, "Send Failed", msg)

    def on_outbound_progress(self, data: dict) -> None:
        file_id = data.get("file_id", "")
        if not file_id:
            return
        if file_id not in self._active_bars:
            bar = QProgressBar()
            bar.setRange(0, 100)
            lbl = QLabel(f"Sending {data.get('filename', 'file')}...")
            lbl.setProperty("class", "muted")
            self.progress_container.addWidget(lbl)
            self.progress_container.addWidget(bar)
            self._active_bars[file_id] = (bar, lbl)

        bar, lbl = self._active_bars[file_id]
        sent = int(data.get("bytes_sent", 0))
        total = max(1, int(data.get("total_bytes", 1)))
        speed = float(data.get("speed_bps", 0.0))
        pct = min(100, int((sent / total) * 100))
        bar.setValue(pct)
        lbl.setText(
            f"Sending {data.get('filename')}: {format_bytes(sent)} / {format_bytes(total)} · {format_speed(speed)}"
        )

    def on_outbound_finished(self, data: dict) -> None:
        file_id = data.get("file_id", "")
        if file_id and file_id in self._active_bars:
            bar, lbl = self._active_bars.pop(file_id)
            self.progress_container.removeWidget(bar)
            self.progress_container.removeWidget(lbl)
            bar.deleteLater()
            lbl.deleteLater()
        elif not file_id:
            # Transfer-level terminal event: clear any lingering bars and hide ready banner
            self.ready_card.hide()
            for fid in list(self._active_bars):
                bar, lbl = self._active_bars.pop(fid)
                self.progress_container.removeWidget(bar)
                self.progress_container.removeWidget(lbl)
                bar.deleteLater()
                lbl.deleteLater()
        self.refresh_transfers()

    def refresh_transfers(self) -> None:
        transfers = self.container.outbound_service.list_all()
        self.outbound_table.setRowCount(len(transfers))
        for row_idx, tr in enumerate(transfers):
            files_list = tr.get("files") or []
            names_preview = ", ".join(f["stored_filename"] for f in files_list[:2])
            if len(files_list) > 2:
                names_preview += f" (+{len(files_list) - 2} more)"

            orig_b = int(tr.get("original_total_bytes") or 0)
            final_b = int(tr.get("total_bytes") or 0)
            if tr.get("quality_mode") == "optimized" and orig_b > final_b > 0:
                size_str = f"{format_bytes(orig_b)} → {format_bytes(final_b)}"
            else:
                size_str = format_bytes(final_b)

            self.outbound_table.setItem(row_idx, 0, QTableWidgetItem(tr.get("destination_device") or "iPhone"))
            self.outbound_table.setItem(row_idx, 1, QTableWidgetItem(names_preview or "—"))
            self.outbound_table.setItem(
                row_idx,
                2,
                QTableWidgetItem("Optimized HD" if tr.get("quality_mode") == "optimized" else "Original"),
            )
            self.outbound_table.setItem(row_idx, 3, QTableWidgetItem(size_str))
            self.outbound_table.setItem(row_idx, 4, QTableWidgetItem(tr["status"].capitalize()))

            if tr["status"] in ("pending", "accepted", "transferring"):
                cancel_btn = QPushButton("Cancel")
                cancel_btn.setProperty("class", "dangerBtn")
                cancel_btn.clicked.connect(
                    lambda _c=False, tid=tr["id"]: self._cancel_transfer(tid)
                )
                self.outbound_table.setCellWidget(row_idx, 5, cancel_btn)
            else:
                done_lbl = QTableWidgetItem("—")
                self.outbound_table.setItem(row_idx, 5, done_lbl)

    def _cancel_transfer(self, transfer_id: str) -> None:
        try:
            self.container.outbound_service.cancel_transfer(transfer_id)
        except OutboundError as exc:
            QMessageBox.warning(self, "Cancel Transfer", exc.message)
        self.refresh_transfers()
