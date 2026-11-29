"""Pairing, QR generation, token hashing, and device authorization tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient


def test_admin_guard_rejects_missing_or_wrong_key(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]

    assert client.get("/api/v1/server/info").status_code == 401
    assert (
        client.get("/api/v1/server/info", headers={"X-Local-Admin-Key": "wrong"}).status_code
        == 401
    )
    ok = client.get("/api/v1/server/info", headers=app_env["admin_headers"])
    assert ok.status_code == 200
    assert ok.json()["status"] == "online"


def test_qr_and_one_time_pairing_claim(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    sess_resp = client.post("/api/v1/pairing/sessions", headers=admin_headers)
    assert sess_resp.status_code == 200
    code = sess_resp.json()["code"]
    assert len(code) >= 20

    qr_resp = client.get("/api/v1/pairing/qr.png", headers=admin_headers)
    assert qr_resp.status_code == 200
    assert qr_resp.headers["content-type"] == "image/png"
    assert qr_resp.content.startswith(b"\x89PNG")

    claim1 = client.post(
        "/api/v1/pairing/claim",
        json={"code": code, "device_name": "My iPhone", "device_type": "iPhone"},
    )
    assert claim1.status_code == 200
    token = claim1.json()["device_token"]
    assert token.startswith("dld_")

    # Raw token must never be stored in SQLite
    container = app_env["container"]
    with container.repo.db.read_conn() as conn:
        row = conn.execute("SELECT token_hash FROM devices WHERE id = ?;", (claim1.json()["device_id"],)).fetchone()
        assert row is not None
        assert row["token_hash"] != token

    # Second claim with same code must fail
    claim2 = client.post(
        "/api/v1/pairing/claim",
        json={"code": code, "device_name": "Attacker", "device_type": "iPhone"},
    )
    assert claim2.status_code == 409


def test_expired_pairing_code_rejected(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    container = app_env["container"]

    sess_resp = client.post("/api/v1/pairing/sessions", headers=admin_headers)
    session_id = sess_resp.json()["session_id"]
    code = sess_resp.json()["code"]

    past = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    with container.repo.db.transaction() as conn:
        conn.execute("UPDATE pairing_sessions SET expires_at = ? WHERE id = ?;", (past, session_id))

    resp = client.post(
        "/api/v1/pairing/claim",
        json={"code": code, "device_name": "Late iPhone"},
    )
    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "PAIRING_CODE_EXPIRED"


def test_device_disconnect_reconnect_and_revoke(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    device_id = paired_device["device_id"]

    # Both Bearer and X-QuickDrop-Token headers work
    assert client.get("/api/v1/auth/verify", headers=paired_device["auth_headers"]).status_code == 200
    assert (
        client.get(
            "/api/v1/auth/verify",
            headers={"X-QuickDrop-Token": paired_device["device_token"]},
        ).status_code
        == 200
    )

    # Disconnect blocks upload/verify with 403
    assert (
        client.post(f"/api/v1/devices/{device_id}/disconnect", headers=admin_headers).status_code
        == 200
    )
    v_disc = client.get("/api/v1/auth/verify", headers=paired_device["auth_headers"])
    assert v_disc.status_code == 403
    assert v_disc.json()["error"]["code"] == "DEVICE_DISCONNECTED"

    # Reconnect restores access
    assert (
        client.post(f"/api/v1/devices/{device_id}/reconnect", headers=admin_headers).status_code
        == 200
    )
    assert client.get("/api/v1/auth/verify", headers=paired_device["auth_headers"]).status_code == 200

    # Revoke permanently invalidates token
    assert (
        client.post(f"/api/v1/devices/{device_id}/revoke", headers=admin_headers).status_code
        == 200
    )
    v_rev = client.get("/api/v1/auth/verify", headers=paired_device["auth_headers"])
    assert v_rev.status_code == 401
    assert v_rev.json()["error"]["code"] == "DEVICE_REVOKED"


def test_pairing_rate_limit(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    for _ in range(10):
        r = client.post(
            "/api/v1/pairing/claim",
            json={"code": "nonexistent_code_12345", "device_name": "Probe"},
        )
        assert r.status_code == 404

    blocked = client.post(
        "/api/v1/pairing/claim",
        json={"code": "nonexistent_code_12345", "device_name": "Probe"},
    )
    assert blocked.status_code == 429


def test_paired_device_survives_full_server_restart(tmp_path: Path, monkeypatch) -> None:
    """Verify paired device tokens remain valid after full server shutdown and restart."""
    from app.core.config import AppConfig
    from app.main import build_container, create_app

    data_dir = tmp_path / "persistent_data"
    received_dir = tmp_path / "persistent_received"
    logs_dir = tmp_path / "persistent_logs"

    monkeypatch.setenv("DLD_DATA_DIR", str(data_dir))
    monkeypatch.setenv("DLD_RECEIVED_DIR", str(received_dir))
    monkeypatch.setenv("DLD_LOGS_DIR", str(logs_dir))

    # Boot 1: pair device
    c1 = build_container(AppConfig())
    app1 = create_app(c1)
    with TestClient(app1) as client1:
        sess = client1.post(
            "/api/v1/pairing/sessions",
            headers={"X-Local-Admin-Key": c1.config.local_admin_key},
        ).json()
        claim = client1.post(
            "/api/v1/pairing/claim",
            json={"code": sess["code"], "device_name": "Persistent iPhone"},
        )
        assert claim.status_code == 200
        raw_token = claim.json()["device_token"]

    # Boot 2: brand new container & FastAPI instance (simulating PC reboot)
    c2 = build_container(AppConfig())
    app2 = create_app(c2)
    with TestClient(app2) as client2:
        verify = client2.get(
            "/api/v1/auth/verify",
            headers={"Authorization": f"Bearer {raw_token}"},
        )
        assert verify.status_code == 200
        assert verify.json()["device_name"] == "Persistent iPhone"

        up = client2.post(
            "/api/v1/upload",
            headers={"Authorization": f"Bearer {raw_token}"},
            files={"file": ("after_reboot.txt", b"still paired!", "text/plain")},
        )
        assert up.status_code == 200
        assert (received_dir / "Files" / "after_reboot.txt").read_bytes() == b"still paired!"


def test_download_pair_config_json_endpoint(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    container = app_env["container"]

    # Missing/invalid token rejected on both config.json and lan-url
    assert client.get("/api/v1/pair/config.json").status_code == 401
    assert client.get("/api/v1/pair/config.json?token=dld_invalidtoken123").status_code == 401
    assert client.get("/api/v1/pair/lan-url").status_code == 401
    assert client.get("/api/v1/pair/lan-url?token=dld_invalidtoken123").status_code == 401

    # Simulate active mDNS so we can verify both default LAN IPv4 (use_ip=true) and mDNS (?use_ip=false)
    container.config.mdns_enabled = True
    container.mdns._active_hostname = "dld-quickdrop.local"
    container.mdns._zeroconf = object()
    container.mdns._service_info = object()
    try:
        # Valid ?token=<device_token> and ?token=Bearer <device_token>
        for tok_param in (
            paired_device["device_token"],
            f"Bearer {paired_device['device_token']}",
        ):
            resp = client.get(f"/api/v1/pair/config.json?token={tok_param}")
            assert resp.status_code == 200
            assert resp.headers["content-type"] == "text/plain; charset=utf-8"
            assert resp.headers["content-disposition"] == 'attachment; filename="config.json"'
            assert resp.headers["x-content-type-options"] == "nosniff"
            assert "\n" not in resp.text and "\r" not in resp.text
            assert resp.text.startswith('{"token":"Bearer dld_')
            data = resp.json()
            assert data["token"] == f"Bearer {paired_device['device_token']}"
            assert data["url"].startswith("http://") and not data["url"].endswith("/")
            assert data["ip_url"].startswith("http://") and not data["ip_url"].endswith("/")
            assert data["mdns_url"] == f"http://dld-quickdrop.local:{container.config.port}"
            assert data["upload_url"] == f"{data['url']}/api/v1/upload"
            if "://127." not in data["ip_url"]:
                assert data["url"] == data["ip_url"]

            # Explicit ?use_ip=false prefers .local URL
            resp_mdns = client.get(f"/api/v1/pair/config.json?token={tok_param}&use_ip=false")
            assert resp_mdns.status_code == 200
            assert resp_mdns.json()["url"] == f"http://dld-quickdrop.local:{container.config.port}"

            # /api/v1/pair/lan-url returns pure clean LAN IPv4 URL as plain text
            lan_resp = client.get(f"/api/v1/pair/lan-url?token={tok_param}")
            assert lan_resp.status_code == 200
            assert lan_resp.headers["content-type"] == "text/plain; charset=utf-8"
            assert lan_resp.text == data["ip_url"]
            assert not lan_resp.text.endswith("/") and "\n" not in lan_resp.text
    finally:
        container.mdns._zeroconf = None
        container.mdns._service_info = None
        container.mdns._active_hostname = None

    # Revoked token rejected
    assert (
        client.post(
            f"/api/v1/devices/{paired_device['device_id']}/revoke",
            headers=admin_headers,
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/pair/config.json?token={paired_device['device_token']}").status_code == 401

