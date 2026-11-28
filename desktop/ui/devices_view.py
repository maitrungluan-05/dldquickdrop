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
        title = QLabel("Paired Devices")
        title.setProperty("class", "cardTitle")
        sub = QLabel("Only paired devices with a valid token can upload files to this PC.")
        sub.setProperty("class", "muted")
        title_col.addWidget(title)
        title_col.addWidget(sub)

        revoke_qr_btn = QPushButton("Invalidate Active QR Codes")
        revoke_qr_btn.clicked.connect(self._revoke_qr_codes)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)

        top_lay.addLayout(title_col, 1)
        top_lay.addWidget(revoke_qr_btn)
        top_lay.addWidget(refresh_btn)
        root.addWidget(top_card)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Device Name", "Type", "Last IP", "Status", "Last Seen", "Actions"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        root.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        devices = self.container.repo.list_devices()
        self.table.setRowCount(len(devices))

        for row_idx, dev in enumerate(devices):
            if int(dev["is_revoked"]) == 1:
                status_text = "Revoked"
            elif int(dev["is_connected"]) == 1:
                status_text = "Connected"
            else:
                status_text = "Disconnected"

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
                    disc_btn = QPushButton("Disconnect")
                    disc_btn.clicked.connect(
                        lambda _c=False, did=dev["id"]: self._set_connected(did, False)
                    )
                    act_lay.addWidget(disc_btn)
                else:
                    reconn_btn = QPushButton("Reconnect")
                    reconn_btn.setProperty("class", "primaryBtn")
                    reconn_btn.clicked.connect(
                        lambda _c=False, did=dev["id"]: self._set_connected(did, True)
                    )
                    act_lay.addWidget(reconn_btn)

                rev_btn = QPushButton("Revoke")
                rev_btn.setProperty("class", "dangerBtn")
                rev_btn.clicked.connect(
                    lambda _c=False, did=dev["id"], nm=dev["name"]: self._revoke_device(did, nm)
                )
                act_lay.addWidget(rev_btn)
            else:
                lbl = QLabel("Permanent")
                lbl.setProperty("class", "muted")
                act_lay.addWidget(lbl)

            self.table.setCellWidget(row_idx, 5, act_widget)

    def _set_connected(self, device_id: str, connected: bool) -> None:
        self.container.pairing_service.disconnect_device(device_id, connected=connected)
        self.refresh()

    def _revoke_device(self, device_id: str, name: str) -> None:
        reply = QMessageBox.question(
            self,
            "Revoke Device",
            f"Permanently revoke '{name}'? It will need to scan a new QR code to send files again.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.container.pairing_service.revoke_device(device_id)
            self.refresh()

    def _revoke_qr_codes(self) -> None:
        count = self.container.pairing_service.revoke_all_sessions()
        QMessageBox.information(
            self,
            "Pairing Sessions Cleared",
            f"Invalidated {count} active pairing QR session(s).",
        )
