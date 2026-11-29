"""Frontend static routes, PWA assets, and bidirectional mobile-viewport Playwright E2E test."""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.core.config import AppConfig
from app.main import build_container, create_app
from tests.test_image_compression import _make_rich_photo


def test_webapp_and_pwa_assets_served(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]

    for path, expected_sub in [
        ("/", "DLD QuickDrop"),
        ("/setup", "Pair This iPhone"),
        ("/pair", "725a987f70404d0c88237c4c6081879f"),
        ("/pair", "ec8bb834639446908c85e6113285720d"),
        ("/pair", "iCloud Drive/Shortcuts/DLDQuickDrop/config.json"),
        ("/pair", "lang-toggle-btn"),
        ("/manifest.json", '"short_name"'),
        ("/sw.js", "dld-quickdrop-shell-v13"),
        ("/static/css/styles.css", "#0B1120"),
        ("/static/js/i18n.js", "Tự động lưu kết nối vào iPhone"),
        ("/static/js/i18n.js", "Auto-Save Connection to iPhone"),
        ("/static/js/api.js", "downloadFileWithProgress"),
        ("/static/js/app.js", "fetchOutboundTransfers"),
        ("/static/js/setup.js", "/api/v1/pairing/claim"),
        ("/static/assets/icon-192.png", ""),
    ]:
        r = client.get(path)
        assert r.status_code == 200, f"Failed serving {path}"
        if expected_sub:
            assert expected_sub in r.text


def test_mobile_webapp_playwright_e2e(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sync_api = pytest.importorskip("playwright.sync_api")

    monkeypatch.setenv("DLD_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DLD_RECEIVED_DIR", str(tmp_path / "received"))
    monkeypatch.setenv("DLD_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("DLD_DISABLE_MDNS", "1")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])

    cfg = AppConfig()
    cfg.port = port
    container = build_container(cfg)
    container.config.port = port
    app = create_app(container)

    uv_server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_config=None,
            access_log=False,
            timeout_graceful_shutdown=1,
        )
    )
    thread = threading.Thread(target=uv_server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 5.0
    while not uv_server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert uv_server.started

    base_url = f"http://127.0.0.1:{port}"
    admin_headers = {"X-Local-Admin-Key": container.config.local_admin_key}

    try:
        sess = httpx.post(
            f"{base_url}/api/v1/pairing/sessions",
            headers=admin_headers,
            timeout=5.0,
        ).json()

        sample_file = tmp_path / "sample_iphone_photo.png"
        _make_rich_photo(sample_file, width=2800, height=1800)
        sample_doc = tmp_path / "notes.txt"
        sample_doc.write_text("QuickDrop mobile browser test", encoding="utf-8")

        pc_outbound_photo = tmp_path / "pc_send_to_iphone.png"
        _make_rich_photo(pc_outbound_photo, width=2800, height=1800)

        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 390, "height": 844},
                locale="en-US",
                accept_downloads=True,
            )
            page = context.new_page()

            # 1. Visit QR setup URL -> auto-claims and strips ?code from URL
            page.goto(f"{base_url}/setup?code={sess['code']}", wait_until="networkidle")
            page.wait_for_selector("#paired-card:not(.hidden)", timeout=5000)
            assert "?code=" not in page.url

            # Default en-US auto-detects English & has zero horizontal overflow
            assert "🇺🇸 EN" in page.inner_text("#lang-toggle-btn")
            assert "Auto-Save Connection to iPhone" in page.inner_text("#auto-save-shortcut-btn")
            assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")

            # Toggle to Vietnamese -> verify full translation, localStorage persistence, and 390px responsiveness
            page.click("#lang-toggle-btn")
            assert "🇻🇳 VI" in page.inner_text("#lang-toggle-btn")
            assert "Tự động lưu kết nối vào iPhone" in page.inner_text("#auto-save-shortcut-btn")
            assert "Tải thủ công config.json" in page.inner_text("#download-config-json-btn")
            assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
            assert page.evaluate("() => localStorage.getItem('dld_quickdrop_lang')") == "vi"

            page.reload(wait_until="networkidle")
            page.wait_for_selector("#paired-card:not(.hidden)", timeout=5000)
            assert "🇻🇳 VI" in page.inner_text("#lang-toggle-btn")
            assert "Tự động lưu kết nối vào iPhone" in page.inner_text("#auto-save-shortcut-btn")

            # Switch back to English before running uploader/receiver assertions
            page.click("#lang-toggle-btn")
            assert "🇺🇸 EN" in page.inner_text("#lang-toggle-btn")

            # Verify 1-tap Zero-Config iCloud Shortcut links and shortcuts:// URL passing config.json API URL
            send_href = page.get_attribute("#install-send-shortcut-btn", "href")
            recv_href = page.get_attribute("#install-receive-shortcut-btn", "href")
            assert send_href == "https://www.icloud.com/shortcuts/725a987f70404d0c88237c4c6081879f"
            assert recv_href == "https://www.icloud.com/shortcuts/ec8bb834639446908c85e6113285720d"

            auto_href = page.get_attribute("#auto-save-shortcut-btn", "href") or ""
            assert auto_href.startswith(
                "shortcuts://run-shortcut?name=Nh%E1%BA%ADn%20DLD%20QuickDrop&input=text&text="
            )
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(auto_href).query)
            passed_cfg = json.loads(qs["text"][0])
            assert passed_cfg["token"].startswith("Bearer dld_")
            assert passed_cfg["url"].startswith("http://") and not passed_cfg["url"].endswith("/")
            assert passed_cfg["upload_url"] == f"{passed_cfg['url']}/api/v1/upload"

            # Verify direct config.json download button and real application/json download
            dl_cfg_href = page.get_attribute("#download-config-json-btn", "href") or ""
            assert dl_cfg_href.startswith("/api/v1/pair/config.json?token=dld_")
            with page.expect_download(timeout=5000) as cfg_dl_info:
                page.click("#download-config-json-btn")
            cfg_dl = cfg_dl_info.value
            assert cfg_dl.suggested_filename == "config.json"
            cfg_dl_path = tmp_path / "downloaded_config.json"
            cfg_dl.save_as(str(cfg_dl_path))
            downloaded_cfg = json.loads(cfg_dl_path.read_text(encoding="utf-8"))
            assert downloaded_cfg["token"].startswith("Bearer dld_")
            assert downloaded_cfg["url"].startswith("http://")

            # 2. Navigate to Web Uploader and verify paired Connected state
            page.click("a:has-text('Open Web Uploader Now')")
            page.wait_for_selector("#uploader-card:not(.hidden)", timeout=5000)
            assert "Connected" in page.inner_text("#conn-label")

            # 3. Toggle Optimized HD mode and send photo + text file (iPhone -> PC)
            page.click("#quality-optimized-btn")
            page.set_input_files("#file-input", [str(sample_file), str(sample_doc)])
            page.wait_for_selector("#selection-summary:not(.hidden)", timeout=3000)
            assert page.locator(".preview-item").count() == 2

            page.click("#send-btn")
            page.wait_for_function(
                "() => Array.from(document.querySelectorAll('#queue-list .queue-item')).filter(el => el.innerText.includes('Saved (')).length === 2",
                timeout=12000,
            )

            # 4. Trigger Windows -> iPhone transfer from backend
            devices = httpx.get(f"{base_url}/api/v1/devices", headers=admin_headers, timeout=5.0).json()["devices"]
            device_id = devices[0]["id"]
            out_resp = httpx.post(
                f"{base_url}/api/v1/outbound/transfers",
                headers=admin_headers,
                json={
                    "device_id": device_id,
                    "file_paths": [str(pc_outbound_photo)],
                    "quality_mode": "optimized",
                },
                timeout=10.0,
            )
            assert out_resp.status_code == 200

            # 5. Switch to Receive from PC tab -> 1-tap Accept & Download
            page.click("#tab-receive-btn")
            page.wait_for_selector("button:has-text('Accept & Download')", timeout=6000)
            with page.expect_download(timeout=8000) as dl_info:
                page.click("button:has-text('Accept & Download')")
            download = dl_info.value
            assert download.suggested_filename.endswith(".jpg")

            browser.close()

        assert (tmp_path / "received" / "Photos" / "sample_iphone_photo.jpg").is_file()
        assert (tmp_path / "received" / "Files" / "notes.txt").is_file()
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
