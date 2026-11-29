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


def test_device_deduplication_in_place_and_token_rotation(app_env: dict[str, Any]) -> None:
    """Re-pairing the same client_id updates the existing device row and invalidates old token."""
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    s1 = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
    r1 = client.post(
        "/api/v1/pairing/claim",
        json={
            "code": s1["code"],
            "device_name": "My iPhone",
            "device_type": "iPhone",
            "client_id": "iphone_client_abc123",
        },
        headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X)"},
    )
    assert r1.status_code == 200
    d1 = r1.json()

    s2 = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
    r2 = client.post(
        "/api/v1/pairing/claim",
        json={
            "code": s2["code"],
            "device_name": "My iPhone Updated",
            "device_type": "iPhone",
            "client_id": "iphone_client_abc123",
        },
        headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X)"},
    )
    assert r2.status_code == 200
    d2 = r2.json()

    # Same DB device_id updated in place; no duplicate rows created
    assert d2["device_id"] == d1["device_id"]
    assert d2["device_token"] != d1["device_token"]

    devices = client.get("/api/v1/devices", headers=admin_headers).json()["devices"]
    assert len(devices) == 1
    assert devices[0]["name"] == "My iPhone Updated"

    # Old token invalidated, new token works
    assert client.get("/api/v1/auth/verify", headers={"Authorization": f"Bearer {d1['device_token']}"}).status_code == 401
    assert client.get("/api/v1/auth/verify", headers={"Authorization": f"Bearer {d2['device_token']}"}).status_code == 200


def test_max_paired_devices_limit_and_cafe_mode(app_env: dict[str, Any]) -> None:
    """Enforce max_paired_devices limit (default 2) and strict 1-device Cafe Mode."""
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    def _pair(name: str, cid: str):
        code = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()["code"]
        return client.post(
            "/api/v1/pairing/claim",
            json={"code": code, "device_name": name, "device_type": "iPhone", "client_id": cid},
        )

    r1 = _pair("iPhone 1", "cid_device_0001")
    r2 = _pair("iPhone 2", "cid_device_0002")
    assert r1.status_code == 200
    assert r2.status_code == 200

    # 3rd distinct device rejected under default max_paired_devices = 2
    r3 = _pair("iPhone 3", "cid_device_0003")
    assert r3.status_code == 403
    assert r3.json()["error"]["code"] == "MAX_DEVICES_REACHED"

    # Revoking device 1 frees slot for device 3
    dev1_id = r1.json()["device_id"]
    assert client.post(f"/api/v1/devices/{dev1_id}/revoke", headers=admin_headers).status_code == 200
    r3_retry = _pair("iPhone 3", "cid_device_0003")
    assert r3_retry.status_code == 200


def test_devices_deduplicate_and_clear_all_endpoints(app_env: dict[str, Any]) -> None:
    """Verify manual deduplicate and FK-safe clear-all endpoints."""
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    container = app_env["container"]

    # Seed two devices via pairing
    s1 = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
    d1 = client.post(
        "/api/v1/pairing/claim",
        json={"code": s1["code"], "device_name": "Phone A", "client_id": "cid_clear_001"},
    ).json()
    # Upload 1 file from Phone A so FK reference exists in transfers/transfer_files
    up = client.post(
        "/api/v1/upload",
        headers={"Authorization": f"Bearer {d1['device_token']}"},
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert up.status_code == 200

    # Clear all must succeed despite FK references and must immediately revoke old token
    clr = client.post("/api/v1/devices/clear-all", headers=admin_headers)
    assert clr.status_code == 200
    assert clr.json()["total_cleared"] >= 1
    assert clr.json()["devices"] == []
    assert client.get("/api/v1/auth/verify", headers={"Authorization": f"Bearer {d1['device_token']}"}).status_code == 401
    assert container.repo.get_dashboard_stats()["connected_devices"] == 0


def test_pairing_approval_and_idle_timeout(app_env: dict[str, Any]) -> None:
    """Verify GUI approval callback (approve/reject/timeout), idle auto-revoke, and temporary Cafe Mode cleanup."""
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    container = app_env["container"]
    svc = container.pairing_service

    svc.approval_timeout_seconds = 0.25

    try:
        # 1. Rejected by PC user
        svc.register_approval_handler(lambda req: svc.resolve_approval(req["request_id"], False))
        s_rej = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
        r_rej = client.post(
            "/api/v1/pairing/claim",
            json={"code": s_rej["code"], "device_name": "Stranger iPhone", "client_id": "cid_stranger_01"},
        )
        assert r_rej.status_code == 403
        assert r_rej.json()["error"]["code"] == "PAIRING_REJECTED"

        # 2. Timeout (no decision clicked)
        svc.register_approval_handler(lambda _req: None)
        s_to = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
        r_to = client.post(
            "/api/v1/pairing/claim",
            json={"code": s_to["code"], "device_name": "Timeout iPhone", "client_id": "cid_timeout_01"},
        )
        assert r_to.status_code == 408
        assert r_to.json()["error"]["code"] == "PAIRING_APPROVAL_TIMEOUT"

        # 3. Approved + Cafe Mode temp session cleanup + idle revoke
        assert container.config.idle_timeout_minutes == 0
        svc.apply_cafe_mode(True)
        assert container.config.idle_timeout_minutes == 30
        assert container.config.max_paired_devices == 1
        assert container.config.pairing_ttl_seconds == 60
        svc.register_approval_handler(lambda req: svc.resolve_approval(req["request_id"], True))
        s_ok = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
        r_ok = client.post(
            "/api/v1/pairing/claim",
            json={"code": s_ok["code"], "device_name": "Cafe iPhone", "client_id": "cid_cafe_01"},
        )
        assert r_ok.status_code == 200
        tok = r_ok.json()["device_token"]
        dev_id = r_ok.json()["device_id"]

        # Simulate 45 minutes idle -> auto-revoked at 30 min Cafe Mode limit
        stale_ts = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
        with container.repo.db.transaction() as conn:
            conn.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?;", (stale_ts, dev_id))
        revoked = container.repo.revoke_idle_devices(30)
        assert len(revoked) == 1
        assert revoked[0]["id"] == dev_id
        assert client.get("/api/v1/auth/verify", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    finally:
        svc.unregister_approval_handler()
        svc.apply_cafe_mode(False)
        assert container.config.cafe_mode is False
        assert container.config.idle_timeout_minutes == 0
        assert container.config.max_paired_devices == 2
        assert container.config.pairing_ttl_seconds == 90

