"""Transfer Monitor & History view with bidirectional tracking, compression stats, and actions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.api.deps import AppContainer
from app.services.outbound_service import OutboundError
from desktop.ui.formatters import format_bytes, format_speed, format_timestamp


class TransfersView(QWidget):
    """Live transfer monitor + searchable bidirectional transfer history."""

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._active_rows: dict[str, tuple[QFrame, QProgressBar, QLabel]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        # Active Transfers Card
        self.active_card = QFrame()
        self.active_card.setProperty("class", "card")
        self.active_layout = QVBoxLayout(self.active_card)
        self.active_layout.setContentsMargins(16, 14, 16, 14)
        self.active_layout.setSpacing(8)
        active_title = QLabel("Live Transfers")
        active_title.setProperty("class", "cardTitle")
        self.active_layout.addWidget(active_title)
        self.active_empty_label = QLabel("No active transfers right now.")
        self.active_empty_label.setProperty("class", "muted")
        self.active_layout.addWidget(self.active_empty_label)
        root.addWidget(self.active_card)

        # Filter Toolbar
        toolbar_card = QFrame()
        toolbar_card.setProperty("class", "card")
        tb = QHBoxLayout(toolbar_card)
        tb.setContentsMargins(14, 10, 14, 10)
        tb.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search filename...")
        self.search_input.textChanged.connect(self.refresh_history)

        self.dir_combo = QComboBox()
        self.dir_combo.addItem("All Directions", "all")
        self.dir_combo.addItem("iPhone → PC", "iphone_to_pc")
        self.dir_combo.addItem("PC → iPhone", "pc_to_iphone")
        self.dir_combo.currentIndexChanged.connect(self.refresh_history)

        self.cat_combo = QComboBox()
        self.cat_combo.addItem("All Categories", "all")
        self.cat_combo.addItem("Photos", "photos")
        self.cat_combo.addItem("Videos", "videos")
        self.cat_combo.addItem("Files", "files")
        self.cat_combo.currentIndexChanged.connect(self.refresh_history)

        self.status_combo = QComboBox()
        self.status_combo.addItem("All Statuses", "all")
        self.status_combo.addItem("Pending", "pending")
        self.status_combo.addItem("Accepted", "accepted")
        self.status_combo.addItem("Completed", "completed")
        self.status_combo.addItem("Failed", "failed")
        self.status_combo.addItem("Cancelled", "cancelled")
        self.status_combo.addItem("Declined", "declined")
        self.status_combo.currentIndexChanged.connect(self.refresh_history)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_history)

        tb.addWidget(self.search_input, 1)
        tb.addWidget(self.dir_combo)
        tb.addWidget(self.cat_combo)
        tb.addWidget(self.status_combo)
        tb.addWidget(refresh_btn)
        root.addWidget(toolbar_card)

        # History Table
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["File", "Direction", "Quality / Size", "Speed", "Status", "Device", "Time", "Type", "Actions"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 9):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        root.addWidget(self.table, 1)
        self.refresh_history()

    def on_transfer_progress(self, data: dict) -> None:
        file_id = data.get("file_id", "")
        if not file_id:
            return
        is_outbound = "bytes_sent" in data
        if file_id not in self._active_rows:
            row = QFrame()
            row.setStyleSheet("background: #0B1120; border: 1px solid #1F2937; border-radius: 8px;")
            lay = QVBoxLayout(row)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(4)
            info = QLabel(f"{data.get('filename', 'file')} — starting...")
            info.setStyleSheet("background: transparent; font-weight: 600;")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            lay.addWidget(info)
            lay.addWidget(bar)
            self.active_layout.addWidget(row)
            self._active_rows[file_id] = (row, bar, info)
            self.active_empty_label.hide()

        _row, bar, info = self._active_rows[file_id]
        transferred = int(data.get("bytes_sent" if is_outbound else "bytes_received", 0))
        total = data.get("total_bytes") if is_outbound else data.get("total_bytes_hint")
        speed = float(data.get("speed_bps", 0.0))
        prefix = "Sending" if is_outbound else "Receiving"
        if total and total > 0:
            pct = min(99, int((transferred / total) * 100))
            bar.setRange(0, 100)
            bar.setValue(pct)
            info.setText(
                f"{prefix} {data.get('filename')} ({format_bytes(transferred)} / {format_bytes(total)}) · {format_speed(speed)}"
            )
        else:
            bar.setRange(0, 0)
            info.setText(
                f"{prefix} {data.get('filename')} ({format_bytes(transferred)}) · {format_speed(speed)}"
            )

    def on_transfer_finished(self, data: dict) -> None:
        file_id = data.get("file_id", "")
        if file_id and file_id in self._active_rows:
            row, _bar, _info = self._active_rows.pop(file_id)
            self.active_layout.removeWidget(row)
            row.deleteLater()
        elif not file_id:
            for fid in list(self._active_rows):
                row, _bar, _info = self._active_rows.pop(fid)
                self.active_layout.removeWidget(row)
                row.deleteLater()
        if not self._active_rows:
            self.active_empty_label.show()
        self.refresh_history()

    def refresh_history(self) -> None:
        q = self.search_input.text().strip()
        direction = self.dir_combo.currentData() or "all"
        cat = self.cat_combo.currentData() or "all"
        status = self.status_combo.currentData() or "all"

        items, _total = self.container.repo.query_files(
            q=q, category=cat, status=status, direction=direction, limit=150, offset=0
        )
        self.table.setRowCount(len(items))

        for row_idx, item in enumerate(items):
            name_item = QTableWidgetItem(item["stored_filename"])
            if item["category"] == "photos" and item["status"] in ("completed", "pending", "accepted"):
                thumb = self.container.file_manager.get_or_create_thumbnail(
                    file_id=item["id"],
                    storage_path=item["storage_path"],
                    max_size=(48, 48),
                )
                if thumb and thumb.is_file():
                    pix = QPixmap(str(thumb))
                    if not pix.isNull():
                        name_item.setIcon(QIcon(pix))

            dir_label = "PC → iPhone" if item.get("direction") == "pc_to_iphone" else "iPhone → PC"
            orig_b = int(item.get("original_size_bytes") or item["size_bytes"] or 0)
            final_b = int(item["size_bytes"] or 0)
            ratio = float(item.get("compression_ratio") or 0.0)
            if item.get("quality_mode") == "optimized" and ratio > 0 and orig_b > final_b:
                pct = int(round(ratio * 100))
                size_str = f"HD: {format_bytes(orig_b)} → {format_bytes(final_b)} (-{pct}%)"
            else:
                size_str = f"{'HD' if item.get('quality_mode') == 'optimized' else 'Orig'}: {format_bytes(final_b)}"

            self.table.setItem(row_idx, 0, name_item)
            self.table.setItem(row_idx, 1, QTableWidgetItem(dir_label))
            self.table.setItem(row_idx, 2, QTableWidgetItem(size_str))
            self.table.setItem(row_idx, 3, QTableWidgetItem(format_speed(item["transfer_speed_bps"])))
            self.table.setItem(row_idx, 4, QTableWidgetItem(item["status"].capitalize()))
            self.table.setItem(row_idx, 5, QTableWidgetItem(item.get("device_name") or "—"))
            self.table.setItem(row_idx, 6, QTableWidgetItem(format_timestamp(item["received_at"])))
            self.table.setItem(row_idx, 7, QTableWidgetItem(item["category"].capitalize()))

            actions_widget = QWidget()
            actions_widget.setStyleSheet("background: transparent;")
            act_lay = QHBoxLayout(actions_widget)
            act_lay.setContentsMargins(4, 2, 4, 2)
            act_lay.setSpacing(6)

            if item.get("direction") == "pc_to_iphone" and item["status"] in (
                "pending",
                "accepted",
                "transferring",
            ):
                cancel_btn = QPushButton("Cancel")
                cancel_btn.setProperty("class", "dangerBtn")
                cancel_btn.clicked.connect(
                    lambda _c=False, tid=item["transfer_id"]: self._cancel_outbound(tid)
                )
                act_lay.addWidget(cancel_btn)
            else:
                open_btn = QPushButton("Folder")
                open_btn.clicked.connect(
                    lambda _checked=False, p=item["storage_path"]: self._open_folder(p)
                )
                act_lay.addWidget(open_btn)
                if item.get("direction") != "pc_to_iphone":
                    del_btn = QPushButton("Delete")
                    del_btn.setProperty("class", "dangerBtn")
                    del_btn.clicked.connect(
                        lambda _checked=False, fid=item["id"], fn=item["stored_filename"]: self._delete_file(fid, fn)
                    )
                    act_lay.addWidget(del_btn)
            self.table.setCellWidget(row_idx, 8, actions_widget)

    def _cancel_outbound(self, transfer_id: str) -> None:
        try:
            self.container.outbound_service.cancel_transfer(transfer_id)
        except OutboundError as exc:
            QMessageBox.warning(self, "Cancel Transfer", exc.message)
        self.refresh_history()

    def _open_folder(self, storage_path: str) -> None:
        target = Path(storage_path)
        if sys.platform == "win32":
            if target.is_file():
                subprocess.Popen(["explorer", f"/select,{target}"])
            elif target.parent.is_dir():
                subprocess.Popen(["explorer", str(target.parent)])
            else:
                subprocess.Popen(["explorer", str(self.container.file_manager.save_dir)])

    def _delete_file(self, file_id: str, filename: str) -> None:
        reply = QMessageBox.question(
            self,
            "Delete File",
            f"Delete '{filename}' from disk and remove from history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        rec = self.container.repo.get_file_by_id(file_id)
        if rec:
            self.container.file_manager.delete_received_file(rec["storage_path"], file_id=file_id)
            self.container.repo.mark_file_deleted(file_id)
        self.refresh_history()
