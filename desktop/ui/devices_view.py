"""Paired devices management view with deduplication, clear-all, and classic Win32 grid."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.api.deps import AppContainer
from app.core.i18n import normalize_language, tr
from desktop.ui.formatters import format_timestamp


class DevicesView(QWidget):
    """Manage paired iPhones/browsers: deduplicate, clear all, disconnect, reconnect, or revoke."""

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container
        self._sort_col: int | None = None
        self._sort_desc: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self.controls_group = QGroupBox()
        top_lay = QHBoxLayout(self.controls_group)
        top_lay.setContentsMargins(8, 8, 8, 6)
        top_lay.setSpacing(6)

        self.sub_lbl = QLabel()
        self.sub_lbl.setProperty("class", "muted")
        self.sub_lbl.setWordWrap(True)

        self.dedup_btn = QPushButton()
        self.dedup_btn.clicked.connect(self._deduplicate_devices)

        self.clear_all_btn = QPushButton()
        self.clear_all_btn.setProperty("class", "dangerBtn")
        self.clear_all_btn.clicked.connect(self._clear_all_devices)

        self.revoke_qr_btn = QPushButton()
        self.revoke_qr_btn.clicked.connect(self._revoke_qr_codes)

        self.refresh_btn = QPushButton()
        self.refresh_btn.clicked.connect(self.refresh)

        top_lay.addWidget(self.sub_lbl, 1)
        top_lay.addWidget(self.dedup_btn)
        top_lay.addWidget(self.clear_all_btn)
        top_lay.addWidget(self.revoke_qr_btn)
        top_lay.addWidget(self.refresh_btn)
        root.addWidget(self.controls_group)

        self.list_group = QGroupBox()
        list_lay = QVBoxLayout(self.list_group)
        list_lay.setContentsMargins(8, 8, 8, 8)

        self.table = QTableWidget(0, 7)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setShowGrid(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.sectionClicked.connect(self._on_header_clicked)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 7):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        list_lay.addWidget(self.table, 1)
        root.addWidget(self.list_group, 1)
        self.retranslate_ui(self.container.config.language)

    def _lang(self) -> str:
        return normalize_language(self.container.config.language)

    def retranslate_ui(self, lang: str) -> None:
        code = normalize_language(lang)
        self.controls_group.setTitle(tr(code, "dev.group.controls"))
        self.list_group.setTitle(tr(code, "dev.group.list"))
        self.sub_lbl.setText(tr(code, "dev.sub"))
        self.dedup_btn.setText(tr(code, "dev.btn.dedup"))
        self.clear_all_btn.setText(tr(code, "dev.btn.clear_all"))
        self.revoke_qr_btn.setText(tr(code, "dev.btn.revoke_qr"))
        self.refresh_btn.setText(tr(code, "common.refresh"))
        self.table.setHorizontalHeaderLabels(
            [
                tr(code, "dev.table.col.name"),
                tr(code, "dev.table.col.type"),
                tr(code, "dev.table.col.ip"),
                tr(code, "dev.table.col.mode"),
                tr(code, "dev.table.col.status"),
                tr(code, "dev.table.col.last_seen"),
                tr(code, "dev.table.col.actions"),
            ]
        )
        self.refresh()

    def _on_header_clicked(self, col: int) -> None:
        if col == 6:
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
        self.refresh()

    def refresh(self) -> None:
        lang = self._lang()
        devices = self.container.repo.list_devices()

        if self._sort_col is not None and 0 <= self._sort_col <= 5:
            def _key(dev: dict) -> str:
                if self._sort_col == 0:
                    return (dev.get("name") or "").lower()
                if self._sort_col == 1:
                    return (dev.get("device_type") or "").lower()
                if self._sort_col == 2:
                    return dev.get("last_ip") or ""
                if self._sort_col == 3:
                    return "1" if int(dev.get("is_temporary") or 0) == 1 else "0"
                if self._sort_col == 4:
                    return f"{dev['is_revoked']}_{1 - int(dev['is_connected'])}"
                return dev.get("last_seen_at") or ""

            devices = sorted(devices, key=_key, reverse=self._sort_desc)

        self.table.setRowCount(len(devices))

        for row_idx, dev in enumerate(devices):
            if int(dev["is_revoked"]) == 1:
                status_text = tr(lang, "dev.status.revoked")
            elif int(dev["is_connected"]) == 1:
                status_text = tr(lang, "dev.status.connected")
            else:
                status_text = tr(lang, "dev.status.disconnected")

            mode_text = tr(
                lang,
                "dev.mode.temporary" if int(dev.get("is_temporary") or 0) == 1 else "dev.mode.permanent",
            )

            self.table.setItem(row_idx, 0, QTableWidgetItem(dev["name"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(dev["device_type"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(dev["last_ip"] or "—"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(mode_text))
            self.table.setItem(row_idx, 4, QTableWidgetItem(status_text))
            self.table.setItem(row_idx, 5, QTableWidgetItem(format_timestamp(dev["last_seen_at"])))

            act_widget = QWidget()
            act_widget.setStyleSheet("background: transparent;")
            act_lay = QHBoxLayout(act_widget)
            act_lay.setContentsMargins(2, 1, 2, 1)
            act_lay.setSpacing(4)

            if int(dev["is_revoked"]) == 0:
                if int(dev["is_connected"]) == 1:
                    disc_btn = QPushButton(tr(lang, "dev.btn.disconnect"))
                    disc_btn.clicked.connect(
                        lambda _c=False, did=dev["id"]: self._set_connected(did, False)
                    )
                    act_lay.addWidget(disc_btn)
                else:
                    reconn_btn = QPushButton(tr(lang, "dev.btn.reconnect"))
                    reconn_btn.setProperty("class", "primaryBtn")
                    reconn_btn.clicked.connect(
                        lambda _c=False, did=dev["id"]: self._set_connected(did, True)
                    )
                    act_lay.addWidget(reconn_btn)

                rev_btn = QPushButton(tr(lang, "dev.btn.revoke"))
                rev_btn.setProperty("class", "dangerBtn")
                rev_btn.clicked.connect(
                    lambda _c=False, did=dev["id"], nm=dev["name"]: self._revoke_device(did, nm)
                )
                act_lay.addWidget(rev_btn)
            else:
                lbl = QLabel(tr(lang, "dev.status.permanent"))
                lbl.setProperty("class", "muted")
                act_lay.addWidget(lbl)

            self.table.setCellWidget(row_idx, 6, act_widget)

    def _set_connected(self, device_id: str, connected: bool) -> None:
        self.container.pairing_service.disconnect_device(device_id, connected=connected)
        self.refresh()

    def _revoke_device(self, device_id: str, name: str) -> None:
        lang = self._lang()
        reply = QMessageBox.question(
            self,
            tr(lang, "dev.confirm_revoke.title"),
            tr(lang, "dev.confirm_revoke.body", name=name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.container.pairing_service.revoke_device(device_id)
            self.refresh()

    def _deduplicate_devices(self) -> None:
        lang = self._lang()
        res = self.container.pairing_service.deduplicate_devices()
        self.refresh()
        if res["removed_count"] > 0:
            QMessageBox.information(
                self,
                tr(lang, "dev.msg.dedup.title"),
                tr(lang, "dev.msg.dedup.body", groups=res["merged_groups"], removed=res["removed_count"]),
            )
        else:
            QMessageBox.information(
                self,
                tr(lang, "dev.msg.dedup.title"),
                tr(lang, "dev.msg.dedup.none"),
            )

    def _clear_all_devices(self) -> None:
        lang = self._lang()
        reply = QMessageBox.question(
            self,
            tr(lang, "dev.confirm_clear.title"),
            tr(lang, "dev.confirm_clear.body"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            res = self.container.pairing_service.clear_all_devices()
            self.refresh()
            QMessageBox.information(
                self,
                tr(lang, "dev.msg.clear.title"),
                tr(lang, "dev.msg.clear.body", count=res["total_cleared"]),
            )

    def _revoke_qr_codes(self) -> None:
        lang = self._lang()
        count = self.container.pairing_service.revoke_all_sessions()
        QMessageBox.information(
            self,
            tr(lang, "dev.msg.qr_revoked.title"),
            tr(lang, "dev.msg.qr_revoked.body", count=count),
        )
