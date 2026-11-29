"""Windows system tray icon and quick actions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app.core.config import AppConfig
from app.core.i18n import tr


class QuickDropTray(QSystemTrayIcon):
    """System tray controller allowing background operation without a terminal."""

    open_dashboard_requested = Signal()
    toggle_server_requested = Signal()
    toggle_language_requested = Signal()
    quit_requested = Signal()

    def __init__(self, config: AppConfig, icon: QIcon, parent=None) -> None:
        super().__init__(icon, parent)
        self.config = config
        self._last_running = False
        self._last_ip = "127.0.0.1"
        self._last_port = config.port

        self._menu = QMenu()
        self._status_action = QAction("", self._menu)
        self._status_action.setEnabled(False)
        self._menu.addAction(self._status_action)
        self._menu.addSeparator()

        self._open_action = QAction("", self._menu)
        self._open_action.triggered.connect(self.open_dashboard_requested.emit)
        self._menu.addAction(self._open_action)

        self._folder_action = QAction("", self._menu)
        self._folder_action.triggered.connect(self._open_received_folder)
        self._menu.addAction(self._folder_action)

        self._toggle_action = QAction("", self._menu)
        self._toggle_action.triggered.connect(self.toggle_server_requested.emit)
        self._menu.addAction(self._toggle_action)

        self._lang_action = QAction("", self._menu)
        self._lang_action.triggered.connect(self.toggle_language_requested.emit)
        self._menu.addAction(self._lang_action)

        self._menu.addSeparator()
        self._quit_action = QAction("", self._menu)
        self._quit_action.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(self._quit_action)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)
        self.retranslate_ui()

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

    def retranslate_ui(self) -> None:
        lang = self.config.language
        self._open_action.setText(tr(lang, "tray.open"))
        self._folder_action.setText(tr(lang, "tray.open_folder"))
        self._lang_action.setText(tr(lang, "tray.switch_lang"))
        self._quit_action.setText(tr(lang, "tray.quit"))
        self.update_server_state(self._last_running, self._last_ip, self._last_port)

    def update_server_state(self, running: bool, ip: str, port: int) -> None:
        self._last_running = running
        self._last_ip = ip
        self._last_port = port
        lang = self.config.language
        if running:
            status_txt = tr(lang, "tray.status.running", ip=ip, port=port)
            self._status_action.setText(status_txt)
            self._toggle_action.setText(tr(lang, "tray.stop_server"))
            self.setToolTip(f"{tr(lang, 'tray.tooltip')} ({status_txt})")
        else:
            status_txt = tr(lang, "tray.status.stopped")
            self._status_action.setText(status_txt)
            self._toggle_action.setText(tr(lang, "tray.start_server"))
            self.setToolTip(f"{tr(lang, 'tray.tooltip')} ({status_txt})")
