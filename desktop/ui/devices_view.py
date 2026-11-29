"""Paired devices management view."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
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
    """Manage paired iPhones/browsers: disconnect, reconnect, or permanently revoke."""

    def __init__(self, container: AppContainer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.container = container

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        top_card = QFrame()
        top_card.setProperty("class", "card")
        top_lay = QHBoxLayout(top_card)
        top_lay.setContentsMargins(16, 14, 16, 14)

        title_col = QVBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setProperty("class", "cardTitle")
        self.sub_lbl = QLabel()
        self.sub_lbl.setProperty("class", "muted")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.sub_lbl)

        self.revoke_qr_btn = QPushButton()
        self.revoke_qr_btn.clicked.connect(self._revoke_qr_codes)
        self.refresh_btn = QPushButton()
        self.refresh_btn.clicked.connect(self.refresh)

        top_lay.addLayout(title_col, 1)
        top_lay.addWidget(self.revoke_qr_btn)
        top_lay.addWidget(self.refresh_btn)
        root.addWidget(top_card)

        self.table = QTableWidget(0, 6)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        root.addWidget(self.table, 1)
        self.retranslate_ui(self.container.config.language)

    def _lang(self) -> str:
        return normalize_language(self.container.config.language)

    def retranslate_ui(self, lang: str) -> None:
        code = normalize_language(lang)
        self.title_lbl.setText(tr(code, "dev.title"))
        self.sub_lbl.setText(tr(code, "dev.sub"))
        self.revoke_qr_btn.setText(tr(code, "dev.btn.revoke_qr"))
        self.refresh_btn.setText(tr(code, "common.refresh"))
        self.table.setHorizontalHeaderLabels(
            [
                tr(code, "dev.table.col.name"),
                tr(code, "dev.table.col.type"),
                tr(code, "dev.table.col.ip"),
                tr(code, "dev.table.col.status"),
                tr(code, "dev.table.col.last_seen"),
                tr(code, "dev.table.col.actions"),
            ]
        )
        self.refresh()

    def refresh(self) -> None:
        lang = self._lang()
        devices = self.container.repo.list_devices()
        self.table.setRowCount(len(devices))

        for row_idx, dev in enumerate(devices):
            if int(dev["is_revoked"]) == 1:
                status_text = tr(lang, "dev.status.revoked")
            elif int(dev["is_connected"]) == 1:
                status_text = tr(lang, "dev.status.connected")
            else:
                status_text = tr(lang, "dev.status.disconnected")

            self.table.setItem(row_idx, 0, QTableWidgetItem(dev["name"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(dev["device_type"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(dev["last_ip"] or "—"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(status_text))
            self.table.setItem(row_idx, 4, QTableWidgetItem(format_timestamp(dev["last_seen_at"])))

            act_widget = QWidget()
            act_widget.setStyleSheet("background: transparent;")
            act_lay = QHBoxLayout(act_widget)
            act_lay.setContentsMargins(4, 2, 4, 2)
            act_lay.setSpacing(6)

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

            self.table.setCellWidget(row_idx, 5, act_widget)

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

    def _revoke_qr_codes(self) -> None:
        lang = self._lang()
        count = self.container.pairing_service.revoke_all_sessions()
        QMessageBox.information(
            self,
            tr(lang, "dev.msg.qr_revoked.title"),
            tr(lang, "dev.msg.qr_revoked.body", count=count),
        )
