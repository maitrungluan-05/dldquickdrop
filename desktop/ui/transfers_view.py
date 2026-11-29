"""Transfer Monitor & History view with bidirectional tracking, compression stats, and actions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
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
from app.core.i18n import normalize_language, tr, tr_category, tr_status
from app.services.outbound_service import OutboundError
from desktop.ui.formatters import format_bytes, format_speed, format_timestamp


class TransfersView(QWidget):
    """Live transfer monitor + searchable bidirectional transfer history."""

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._active_rows: dict[str, tuple[QFrame, QProgressBar, QLabel]] = {}
        self._sort_col: int | None = None
        self._sort_desc: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Active Transfers GroupBox
        self.active_card = QGroupBox()
        self.active_layout = QVBoxLayout(self.active_card)
        self.active_layout.setContentsMargins(8, 8, 8, 8)
        self.active_layout.setSpacing(6)
        self.active_empty_label = QLabel()
        self.active_empty_label.setProperty("class", "muted")
        self.active_layout.addWidget(self.active_empty_label)
        root.addWidget(self.active_card)

        # Filter Toolbar
        toolbar_card = QFrame()
        toolbar_card.setProperty("class", "card")
        tb = QHBoxLayout(toolbar_card)
        tb.setContentsMargins(8, 6, 8, 6)
        tb.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.textChanged.connect(self.refresh_history)

        self.dir_combo = QComboBox()
        self.dir_combo.addItem("", "all")
        self.dir_combo.addItem("", "iphone_to_pc")
        self.dir_combo.addItem("", "pc_to_iphone")
        self.dir_combo.currentIndexChanged.connect(self.refresh_history)

        self.cat_combo = QComboBox()
        self.cat_combo.addItem("", "all")
        self.cat_combo.addItem("", "photos")
        self.cat_combo.addItem("", "videos")
        self.cat_combo.addItem("", "files")
        self.cat_combo.currentIndexChanged.connect(self.refresh_history)

        self.status_combo = QComboBox()
        self.status_combo.addItem("", "all")
        self.status_combo.addItem("", "pending")
        self.status_combo.addItem("", "accepted")
        self.status_combo.addItem("", "completed")
        self.status_combo.addItem("", "failed")
        self.status_combo.addItem("", "cancelled")
        self.status_combo.addItem("", "declined")
        self.status_combo.currentIndexChanged.connect(self.refresh_history)

        self.refresh_btn = QPushButton()
        self.refresh_btn.clicked.connect(self.refresh_history)

        tb.addWidget(self.search_input, 1)
        tb.addWidget(self.dir_combo)
        tb.addWidget(self.cat_combo)
        tb.addWidget(self.status_combo)
        tb.addWidget(self.refresh_btn)
        root.addWidget(toolbar_card)

        # History DataGrid
        self.table = QTableWidget(0, 9)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setShowGrid(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.sectionClicked.connect(self._on_header_clicked)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 9):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        root.addWidget(self.table, 1)
        self.retranslate_ui(self.container.config.language)

    def _lang(self) -> str:
        return normalize_language(self.container.config.language)

    def retranslate_ui(self, lang: str) -> None:
        code = normalize_language(lang)
        self.active_card.setTitle(tr(code, "xfer.active.title"))
        self.active_empty_label.setText(tr(code, "xfer.active.empty"))
        self.search_input.setPlaceholderText(tr(code, "xfer.filter.search"))

        for combo, keys in (
            (self.dir_combo, ["xfer.filter.dir.all", "xfer.filter.dir.in", "xfer.filter.dir.out"]),
            (
                self.cat_combo,
                ["xfer.filter.cat.all", "xfer.filter.cat.photos", "xfer.filter.cat.videos", "xfer.filter.cat.files"],
            ),
            (
                self.status_combo,
                [
                    "xfer.filter.status.all",
                    "xfer.filter.status.pending",
                    "xfer.filter.status.accepted",
                    "xfer.filter.status.completed",
                    "xfer.filter.status.failed",
                    "xfer.filter.status.cancelled",
                    "xfer.filter.status.declined",
                ],
            ),
        ):
            combo.blockSignals(True)
            for idx, key in enumerate(keys):
                combo.setItemText(idx, tr(code, key))
            combo.blockSignals(False)

        self.refresh_btn.setText(tr(code, "common.refresh"))
        self.table.setHorizontalHeaderLabels(
            [
                tr(code, "xfer.table.col.file"),
                tr(code, "xfer.table.col.dir"),
                tr(code, "xfer.table.col.size"),
                tr(code, "xfer.table.col.speed"),
                tr(code, "xfer.table.col.status"),
                tr(code, "xfer.table.col.device"),
                tr(code, "xfer.table.col.time"),
                tr(code, "xfer.table.col.type"),
                tr(code, "xfer.table.col.actions"),
            ]
        )
        self.refresh_history()

    def on_transfer_progress(self, data: dict) -> None:
        file_id = data.get("file_id", "")
        if not file_id:
            return
        is_outbound = "bytes_sent" in data
        if file_id not in self._active_rows:
            row = QFrame()
            row.setStyleSheet("background: #FFFFFF; border: 1px solid #A0A0A0; border-radius: 0px;")
            lay = QVBoxLayout(row)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(4)
            info = QLabel(tr(self._lang(), "xfer.active.starting", name=data.get("filename", "file")))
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
        prefix = tr(self._lang(), "xfer.active.sending" if is_outbound else "xfer.active.receiving")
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

    def _on_header_clicked(self, col: int) -> None:
        if col == 8:
            return
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = False
        self.table.horizontalHeader().setSortIndicator(
            col,
            Qt.SortOrder.DescendingOrder if self._sort_desc else Qt.SortOrder.AscendingOrder,
        )
        self.refresh_history()

    def refresh_history(self) -> None:
        lang = self._lang()
        q = self.search_input.text().strip()
        direction = self.dir_combo.currentData() or "all"
        cat = self.cat_combo.currentData() or "all"
        status = self.status_combo.currentData() or "all"

        items, _total = self.container.repo.query_files(
            q=q, category=cat, status=status, direction=direction, limit=150, offset=0
        )

        if self._sort_col is not None and 0 <= self._sort_col <= 7:
            def _key(it: dict):
                if self._sort_col == 0:
                    return (it.get("stored_filename") or "").lower()
                if self._sort_col == 1:
                    return it.get("direction") or ""
                if self._sort_col == 2:
                    return int(it.get("size_bytes") or 0)
                if self._sort_col == 3:
                    return float(it.get("transfer_speed_bps") or 0.0)
                if self._sort_col == 4:
                    return it.get("status") or ""
                if self._sort_col == 5:
                    return (it.get("device_name") or "").lower()
                if self._sort_col == 6:
                    return it.get("received_at") or ""
                return it.get("category") or ""

            items = sorted(items, key=_key, reverse=self._sort_desc)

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
                q_tag = "HD" if item.get("quality_mode") == "optimized" else tr(lang, "qual.original")
                size_str = f"{q_tag}: {format_bytes(final_b)}"

            self.table.setItem(row_idx, 0, name_item)
            self.table.setItem(row_idx, 1, QTableWidgetItem(dir_label))
            self.table.setItem(row_idx, 2, QTableWidgetItem(size_str))
            self.table.setItem(row_idx, 3, QTableWidgetItem(format_speed(item["transfer_speed_bps"])))
            self.table.setItem(row_idx, 4, QTableWidgetItem(tr_status(lang, item["status"])))
            self.table.setItem(row_idx, 5, QTableWidgetItem(item.get("device_name") or "—"))
            self.table.setItem(row_idx, 6, QTableWidgetItem(format_timestamp(item["received_at"])))
            self.table.setItem(row_idx, 7, QTableWidgetItem(tr_category(lang, item["category"])))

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
                cancel_btn = QPushButton(tr(lang, "common.cancel"))
                cancel_btn.setProperty("class", "dangerBtn")
                cancel_btn.clicked.connect(
                    lambda _c=False, tid=item["transfer_id"]: self._cancel_outbound(tid)
                )
                act_lay.addWidget(cancel_btn)
            else:
                open_btn = QPushButton(tr(lang, "xfer.btn.folder"))
                open_btn.clicked.connect(
                    lambda _checked=False, p=item["storage_path"]: self._open_folder(p)
                )
                act_lay.addWidget(open_btn)
                if item.get("direction") != "pc_to_iphone":
                    del_btn = QPushButton(tr(lang, "common.delete"))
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
            QMessageBox.warning(self, tr(self._lang(), "xfer.msg.cancel_title"), exc.message)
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
        lang = self._lang()
        reply = QMessageBox.question(
            self,
            tr(lang, "xfer.confirm_delete.title"),
            tr(lang, "xfer.confirm_delete.body", filename=filename),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        rec = self.container.repo.get_file_by_id(file_id)
        if rec:
            self.container.file_manager.delete_received_file(rec["storage_path"], file_id=file_id)
            self.container.repo.mark_file_deleted(file_id)
        self.refresh_history()
