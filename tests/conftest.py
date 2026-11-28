"""Shared pytest fixtures for isolated DLD QuickDrop tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppConfig
from app.main import build_container, create_app


@pytest.fixture
def app_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    data_dir = tmp_path / "data"
    received_dir = tmp_path / "received"
    logs_dir = tmp_path / "logs"

    monkeypatch.setenv("DLD_DATA_DIR", str(data_dir))
    monkeypatch.setenv("DLD_RECEIVED_DIR", str(received_dir))
    monkeypatch.setenv("DLD_LOGS_DIR", str(logs_dir))
    monkeypatch.setenv("DLD_DISABLE_MDNS", "1")

    cfg = AppConfig()
    container = build_container(cfg)
    app = create_app(container)

    with TestClient(app) as client:
        yield {
            "app": app,
            "container": container,
            "client": client,
            "admin_headers": {"X-Local-Admin-Key": container.config.local_admin_key},
            "data_dir": data_dir,
            "received_dir": received_dir,
            "logs_dir": logs_dir,
        }


@pytest.fixture
def paired_device(app_env: dict[str, Any]) -> dict[str, Any]:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    resp = client.post("/api/v1/pairing/sessions", headers=admin_headers)
    assert resp.status_code == 200
    session = resp.json()

    claim = client.post(
        "/api/v1/pairing/claim",
        json={"code": session["code"], "device_name": "Test iPhone", "device_type": "iPhone"},
    )
    assert claim.status_code == 200
    data = claim.json()
    return {
        **data,
        "auth_headers": {"Authorization": f"Bearer {data['device_token']}"},
    }
