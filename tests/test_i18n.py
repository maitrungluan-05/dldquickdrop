"""Tests for bilingual VI/EN i18n dictionary parity, OS detection, settings persistence, and desktop UI toggling."""

from __future__ import annotations

import locale
import os
import re
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.i18n import (
    TRANSLATIONS,
    detect_system_language,
    normalize_language,
    tr,
)

_FMT_VAR_RE = re.compile(r"\{([a-zA-Z0-9_]+)(?:[:!][^}]*)?\}")


def test_translation_key_parity_and_placeholders() -> None:
    en_keys = set(TRANSLATIONS["en"].keys())
    vi_keys = set(TRANSLATIONS["vi"].keys())
    assert en_keys == vi_keys, f"Key mismatch: en-vi={en_keys - vi_keys}, vi-en={vi_keys - en_keys}"

    for key in en_keys:
        en_val = TRANSLATIONS["en"][key]
        vi_val = TRANSLATIONS["vi"][key]
        assert isinstance(en_val, str) and en_val.strip(), f"Empty EN string for {key}"
        assert isinstance(vi_val, str) and vi_val.strip(), f"Empty VI string for {key}"
        assert set(_FMT_VAR_RE.findall(en_val)) == set(_FMT_VAR_RE.findall(vi_val)), (
            f"Format placeholder mismatch for {key}"
        )


def test_normalize_and_detect_system_language(monkeypatch: pytest.MonkeyPatch) -> None:
    assert normalize_language("vi") == "vi"
    assert normalize_language("vi-VN") == "vi"
    assert normalize_language("Vietnamese_Vietnam") == "vi"
    assert normalize_language("en-US") == "en"
    assert normalize_language("ja-JP") == "en"
    assert normalize_language(None) == "en"

    assert tr("vi", "nav.donate") == "☕ Ủng hộ tác giả"
    assert tr("en", "nav.donate") == "☕ Buy me a coffee"

    monkeypatch.setattr(locale, "getlocale", lambda *a, **kw: ("vi_VN", "UTF-8"))
    monkeypatch.setattr(
        "app.core.i18n.ctypes",
        types.SimpleNamespace(windll=types.SimpleNamespace(kernel32=types.SimpleNamespace(GetUserDefaultUILanguage=lambda: 0x042A))),
    )
    assert detect_system_language() == "vi"


def test_settings_language_persistence(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    headers = app_env["admin_headers"]
    container = app_env["container"]

    resp_vi = client.put("/api/v1/settings", headers=headers, json={"language": "vi"})
    assert resp_vi.status_code == 200
    assert resp_vi.json()["settings"]["language"] == "vi"
    assert container.repo.get_all_settings()["language"] == "vi"

    resp_en = client.put("/api/v1/settings", headers=headers, json={"language": "en"})
    assert resp_en.status_code == 200
    assert resp_en.json()["settings"]["language"] == "en"
    assert container.repo.get_all_settings()["language"] == "en"

    bad = client.put("/api/v1/settings", headers=headers, json={"language": "fr"})
    assert bad.status_code == 422


def test_desktop_main_window_live_language_toggle(tmp_path: Path) -> None:
    script = """
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from app.core.config import AppConfig
from app.main import build_container
from desktop.ui.main_window import MainWindow

class _DummyServerRunner:
    def __init__(self) -> None:
        self.running = False
        self.last_error = None
    def start(self) -> None:
        self.running = True
    def stop(self) -> None:
        self.running = False
    def restart(self) -> None:
        self.running = True

qt_app = QApplication.instance() or QApplication([])
cfg = AppConfig()
container = build_container(cfg)
container.config.apply_settings_dict({"language": "en"})
runner = _DummyServerRunner()

win = MainWindow(container=container, server_runner=runner, app_icon=QIcon(), enable_tray=False)
try:
    assert win.lang_btn.text() == "🇺🇸 EN"
    assert win.donate_btn.text() == "☕ Buy me a coffee"
    assert win.tabs.tabText(0) == "Dashboard"
    assert win.cafe_btn.text() == "Public Wi-Fi: Normal"

    win.toggle_language()
    qt_app.processEvents()
    assert container.config.language == "vi"
    assert win.lang_btn.text() == "🇻🇳 VI"
    assert win.donate_btn.text() == "☕ Ủng hộ tác giả"
    assert win.tabs.tabText(0) == "Tổng quan"
    assert win.cafe_btn.text() == "Wi-Fi công cộng: Tắt"
    assert win.settings_view.lang_combo.currentData() == "vi"
    assert container.repo.get_all_settings()["language"] == "vi"

    win.toggle_language()
    qt_app.processEvents()
    assert container.config.language == "en"
    assert win.lang_btn.text() == "🇺🇸 EN"
    assert win.tabs.tabText(0) == "Dashboard"
finally:
    win.dashboard_view._countdown_timer.stop()
    container.events.unsubscribe_sync(win._on_bus_event)
    win.close()
    qt_app.processEvents()
"""
    env = {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen",
        "DLD_DATA_DIR": str(tmp_path / "data"),
        "DLD_RECEIVED_DIR": str(tmp_path / "received"),
        "DLD_LOGS_DIR": str(tmp_path / "logs"),
        "DLD_DISABLE_MDNS": "1",
    }
    res = subprocess.run([sys.executable, "-c", script], env=env, check=False)
    assert res.returncode == 0
