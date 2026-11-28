"""Windows system tray icon and quick actions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app.core.config import AppConfig


class QuickDropTray(QSystemTrayIcon):
    """System tray controller allowing background operation without a terminal."""

    open_dashboard_requested = Signal()
    toggle_server_requested = Signal()
    quit_requested = Signal()

    def __init__(self, config: AppConfig, icon: QIcon, parent=None) -> None:
        super().__init__(icon, parent)
        self.config = config
        self.setToolTip("DLD QuickDrop")

        self._menu = QMenu()
        self._status_action = QAction("Receiver: Starting...", self._menu)
        self._status_action.setEnabled(False)
        self._menu.addAction(self._status_action)
        self._menu.addSeparator()

        open_action = QAction("Open Dashboard", self._menu)
        open_action.triggered.connect(self.open_dashboard_requested.emit)
        self._menu.addAction(open_action)

        folder_action = QAction("Open Received Folder", self._menu)
        folder_action.triggered.connect(self._open_received_folder)
        self._menu.addAction(folder_action)

        self._toggle_action = QAction("Stop Receiver", self._menu)
        self._toggle_action.triggered.connect(self.toggle_server_requested.emit)
        self._menu.addAction(self._toggle_action)

        self._menu.addSeparator()
        quit_action = QAction("Quit DLD QuickDrop", self._menu)
        quit_action.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(quit_action)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_dashboard_requested.emit()

    def _open_received_folder(self) -> None:
        target = Path(self.config.received_dir)
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(target)])

    def update_server_state(self, running: bool, ip: str, port: int) -> None:
        if running:
            self._status_action.setText(f"Online — {ip}:{port}")
            self._toggle_action.setText("Stop Receiver")
            self.setToolTip(f"DLD QuickDrop (Online: {ip}:{port})")
        else:
            self._status_action.setText("Receiver: Offline")
            self._toggle_action.setText("Start Receiver")
            self.setToolTip("DLD QuickDrop (Offline)")
