"""mDNS (.local), Windows system integration API, and open-source repo hygiene tests."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from zeroconf import NonUniqueNameException

from app.core.mdns import MDNSBroadcaster, sanitize_mdns_hostname
from app.services.pairing_service import PairingService


def test_sanitize_mdns_hostname() -> None:
    assert sanitize_mdns_hostname("DLD QuickDrop!") == "dld-quickdrop"
    assert sanitize_mdns_hostname("my-pc.local") == "my-pc"
    assert sanitize_mdns_hostname("   ") == "dld-quickdrop"
    assert sanitize_mdns_hostname("Tuan_Laptop_01") == "tuan-laptop-01"


def test_mdns_broadcaster_live_and_conflict_fallback(monkeypatch) -> None:
    unique_label = f"dld-test-{uuid.uuid4().hex[:6]}"
    broadcaster = MDNSBroadcaster(unique_label)
    started = broadcaster.start("192.0.2.10", 8765)
    try:
        if started:
            assert broadcaster.is_active is True
            assert broadcaster.active_hostname == f"{unique_label}.local"
    finally:
        broadcaster.stop()
        assert broadcaster.is_active is False

    # Simulate hostname collision on first attempt -> falls back to dld-quickdrop-2.local
    attempts: list[str] = []

    class _FakeZeroconf:
        def __init__(self, **_kwargs) -> None:
            pass

        def register_service(self, info, **_kwargs) -> None:
            attempts.append(info.server)
            if len(attempts) == 1:
                raise NonUniqueNameException()

        def unregister_service(self, _info) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setattr("app.core.mdns.Zeroconf", _FakeZeroconf)
    b2 = MDNSBroadcaster("dld-quickdrop")
    assert b2.start("192.0.2.20", 8765) is True
    assert b2.active_hostname == "dld-quickdrop-2.local"
    assert attempts == ["dld-quickdrop.local.", "dld-quickdrop-2.local."]
    b2.stop()


def test_mdns_update_skips_unchanged_and_rebinds_on_ip_change(monkeypatch) -> None:
    registrations: list[tuple[str, list[bytes]]] = []

    class _FakeZeroconf:
        def __init__(self, **_kwargs) -> None:
            pass

        def register_service(self, info, **_kwargs) -> None:
            registrations.append((info.server, list(info.addresses)))

        def unregister_service(self, _info) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setattr("app.core.mdns.Zeroconf", _FakeZeroconf)
    b = MDNSBroadcaster("dld-quickdrop")
    assert b.start("192.0.2.10", 8765) is True
    assert len(registrations) == 1

    # Calling update with identical IP/port/hostname must be a no-op
    assert b.update("192.0.2.10", 8765, base_hostname="dld-quickdrop") is True
    assert len(registrations) == 1

    # Changing LAN IP must re-register immediately
    assert b.update("192.0.2.99", 8765, base_hostname="dld-quickdrop") is True
    assert len(registrations) == 2
    b.stop()


def test_pairing_prefers_mdns_local_with_ip_fallback(app_env: dict[str, Any]) -> None:
    container = app_env["container"]
    container.config.mdns_enabled = True
    container.mdns._active_hostname = "dld-quickdrop.local"
    container.mdns._zeroconf = object()
    container.mdns._service_info = object()

    try:
        ps: PairingService = container.pairing_service
        assert ps.get_base_url() == f"http://dld-quickdrop.local:{container.config.port}"
        sess = ps.create_session()
        assert sess["setup_url"].startswith(f"http://dld-quickdrop.local:{container.config.port}/setup?code=")
        assert sess["fallback_setup_url"].startswith("http://")
        assert "dld-quickdrop.local" not in sess["fallback_setup_url"]
    finally:
        container.mdns._zeroconf = None
        container.mdns._service_info = None
        container.mdns._active_hostname = None


def test_system_status_and_autostart_api(app_env: dict[str, Any], monkeypatch) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    fake_state = {"enabled": False}

    def _fake_set(enabled: bool, start_minimized: bool = True):
        fake_state["enabled"] = enabled
        return True, None

    monkeypatch.setattr("app.api.routes_settings.set_windows_autostart", _fake_set)
    monkeypatch.setattr(
        "app.api.routes_settings.is_windows_autostart_enabled",
        lambda: fake_state["enabled"],
    )
    monkeypatch.setattr("app.api.routes_settings.check_windows_firewall_rule", lambda _p: True)

    st = client.get("/api/v1/system/status", headers=admin_headers)
    assert st.status_code == 200
    assert st.json()["firewall_rule_exists"] is True

    on = client.post(
        "/api/v1/system/autostart",
        headers=admin_headers,
        json={"enabled": True, "start_minimized": True},
    )
    assert on.status_code == 200
    assert on.json()["autostart_enabled"] is True

    off = client.post(
        "/api/v1/system/autostart",
        headers=admin_headers,
        json={"enabled": False, "start_minimized": True},
    )
    assert off.status_code == 200
    assert off.json()["autostart_enabled"] is False


def test_open_source_hygiene_no_personal_hardcoded_values() -> None:
    """Ensure no personal IPs, ISP DNS, or private local drive paths exist in tracked source/docs."""
    repo_root = Path(__file__).resolve().parent.parent
    forbidden = re.compile(r"(192\.168\.1\.228|116\.97\.90\.|TRUNG LUU|D:\\DLD|D:/DLD)", re.IGNORECASE)

    scan_paths: list[Path] = []
    for folder in ("app", "desktop", "frontend", "scripts", "ios", "docs"):
        p = repo_root / folder
        if p.is_dir():
            for item in p.rglob("*"):
                if item.is_file() and item.suffix.lower() in {
                    ".py", ".html", ".js", ".css", ".json", ".ps1", ".md", ".spec", ".txt", ".bat", ".vbs"
                }:
                    scan_paths.append(item)
    for root_file in repo_root.glob("*.md"):
        scan_paths.append(root_file)
    for cfg_file in (".env.example", "requirements.txt", "run_app.py"):
        fp = repo_root / cfg_file
        if fp.is_file():
            scan_paths.append(fp)

    violations: list[str] = []
    for path in scan_paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if forbidden.search(text):
            violations.append(str(path.relative_to(repo_root)))

    assert violations == [], f"Personal hardcoded values found in: {violations}"
