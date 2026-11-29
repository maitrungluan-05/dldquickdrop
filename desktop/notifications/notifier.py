"""Debounced Windows tray notification manager to avoid notification spam."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QSystemTrayIcon

from app.core.config import AppConfig
from app.core.i18n import tr


def _fmt_bytes(num: int) -> str:
    val = float(max(0, num))
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.0f} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{num} B"


class NotificationManager(QObject):
    """Batches rapid incoming file completions into one clean Windows notification."""

    def __init__(self, tray_icon: QSystemTrayIcon, config: AppConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.tray_icon = tray_icon
        self.config = config
        self._count = 0
        self._total_bytes = 0
        self._device_name = "iPhone"
        self._last_folder: Path = config.received_dir
        self._batch_started_at: float | None = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._flush)

        self.tray_icon.messageClicked.connect(self._open_last_folder)

    def notify_file_completed(self, payload: dict) -> None:
        if not self.config.notifications_enabled:
            return
        if not QSystemTrayIcon.supportsMessages():
            return

        self._count += 1
        self._total_bytes += int(payload.get("size_bytes", 0))
        self._device_name = str(payload.get("device_name") or "iPhone")
        storage_path = payload.get("storage_path")
        if storage_path:
            self._last_folder = Path(storage_path).parent

        now = time.monotonic()
        if self._batch_started_at is None:
            self._batch_started_at = now

        # Flush immediately if continuous stream exceeded 8s so user still gets periodic feedback
        if (now - self._batch_started_at) >= 8.0:
            self._timer.stop()
            self._flush()
        else:
            delay_ms = int(self.config.notification_debounce_sec * 1000)
            self._timer.start(max(500, delay_ms))

    def _flush(self) -> None:
        if self._count <= 0:
            return
        count = self._count
        total_bytes = self._total_bytes
        device_name = self._device_name

        self._count = 0
        self._total_bytes = 0
        self._batch_started_at = None

        lang = self.config.language
        noun = tr(lang, "notif.noun.one" if count == 1 else "notif.noun.many")
        title = tr(lang, "notif.complete.title")
        body = tr(
            lang,
            "notif.complete.body",
            count=count,
            noun=noun,
            size=_fmt_bytes(total_bytes),
            device=device_name,
        )
        self.tray_icon.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 5000)

    def _open_last_folder(self) -> None:
        folder = self._last_folder if self._last_folder.is_dir() else self.config.received_dir
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(folder)])
