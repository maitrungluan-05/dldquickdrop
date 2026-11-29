"""Full live-Uvicorn integration test simulating iPhone Pairing + Shortcuts + WebSocket."""

from __future__ import annotations

import hashlib
import io
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from PIL import Image
from websockets.sync.client import connect as ws_connect

from app.core.config import AppConfig
from app.main import build_container, create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_end_to_end_live_uvicorn_and_websocket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DLD_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DLD_RECEIVED_DIR", str(tmp_path / "received"))
    monkeypatch.setenv("DLD_LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("DLD_DISABLE_MDNS", "1")

    port = _find_free_port()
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
        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            # 1. Dashboard creates QR pairing session
            sess = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()

            # 2. Simulated iPhone claims session via setup URL code
            claim = client.post(
                "/api/v1/pairing/claim",
                json={"code": sess["code"], "device_name": "iPhone 16 Pro", "device_type": "iPhone"},
            )
            assert claim.status_code == 200
            token = claim.json()["device_token"]
            device_id = claim.json()["device_id"]

            # 3. Connect WebSocket to verify live server events
            ws_url = f"ws://127.0.0.1:{port}/api/v1/ws/events?admin_key={container.config.local_admin_key}"
            with ws_connect(ws_url) as ws:
                hello = ws.recv()
                assert "connected" in hello

                # 4. Simulated Apple Shortcut uploads 2 photos + 1 video
                img_buf = io.BytesIO()
                Image.new("RGB", (100, 100), (16, 185, 129)).save(img_buf, format="PNG")
                img_bytes = img_buf.getvalue()
                vid_bytes = b"\x00\x00\x00\x14ftypqt  " + (b"M" * 65536)

                up = client.post(
                    "/api/v1/upload",
                    headers={"Authorization": f"Bearer {token}", "X-Source": "shortcut"},
                    files=[
                        ("file", ("IMG_9001.png", img_bytes, "image/png")),
                        ("file", ("VID_9002.MOV", vid_bytes, "video/quicktime")),
                    ],
                )
                assert up.status_code == 200
                assert up.json()["completed_files"] == 2

                # Drain WS events and confirm file_completed fired
                seen_events = []
                for _ in range(10):
                    try:
                        seen_events.append(ws.recv(timeout=1.0))
                    except TimeoutError:
                        break
                joined = "\n".join(seen_events)
                assert "file_completed" in joined

            # 5. Verify exact files on disk
            saved_img = (tmp_path / "received" / "Photos" / "IMG_9001.png").read_bytes()
            saved_vid = (tmp_path / "received" / "Videos" / "VID_9002.MOV").read_bytes()
            assert hashlib.sha256(saved_img).hexdigest() == hashlib.sha256(img_bytes).hexdigest()
            assert hashlib.sha256(saved_vid).hexdigest() == hashlib.sha256(vid_bytes).hexdigest()

            # 6. Revoke device and confirm next upload fails immediately
            assert client.post(f"/api/v1/devices/{device_id}/revoke", headers=admin_headers).status_code == 200
            denied = client.post(
                "/api/v1/upload",
                headers={"Authorization": f"Bearer {token}"},
                files={"file": ("blocked.png", img_bytes, "image/png")},
            )
            assert denied.status_code == 401
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
