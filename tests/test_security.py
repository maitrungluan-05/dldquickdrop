"""Security tests: auth enforcement, path traversal, blocked executables, and log redaction."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.security.validator import sanitize_filename


def test_unauthenticated_upload_rejected(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    r = client.post(
        "/api/v1/upload",
        files={"file": ("test.txt", b"hello", "text/plain")},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "AUTH_MISSING"


def test_filename_sanitization_blocks_traversal_and_reserved() -> None:
    assert sanitize_filename("../../etc/passwd.txt") == "passwd.txt"
    assert sanitize_filename(r"..\..\..\Windows\System32\evil.jpg") == "evil.jpg"
    assert sanitize_filename("C:\\Users\\test\\CON.txt") == "file_CON.txt"
    assert sanitize_filename("bad\x00name<>|?.png").endswith(".png")
    assert "/" not in sanitize_filename("a/b/c.png")
    assert "\\" not in sanitize_filename("a\\b\\c.png")


def test_blocked_executable_extensions_rejected(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    for name in ("payload.exe", "run.bat", "script.ps1", "evil.vbs", "shortcut.lnk"):
        r = client.post(
            "/api/v1/upload",
            headers=paired_device["auth_headers"],
            files={"file": (name, b"echo test", "application/octet-stream")},
        )
        assert r.status_code == 415
        assert r.json()["error"]["code"] == "BLOCKED_FILE_TYPE"


def test_disguised_pe_executable_rejected(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    fake_jpg = b"MZ\x90\x00\x03\x00\x00\x00" + (b"\x00" * 64)
    r = client.post(
        "/api/v1/upload",
        headers=paired_device["auth_headers"],
        files={"file": ("innocent.jpg", fake_jpg, "image/jpeg")},
    )
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "DISGUISED_EXECUTABLE"


def test_logs_never_contain_raw_tokens_or_codes(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    logs_dir: Path = app_env["logs_dir"]
    container = app_env["container"]

    sess = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
    raw_code = sess["code"]

    claim = client.post(
        "/api/v1/pairing/claim",
        json={"code": raw_code, "device_name": "Audit iPhone"},
    ).json()
    raw_token = claim["device_token"]

    client.post(
        "/api/v1/upload",
        headers={"Authorization": f"Bearer {raw_token}"},
        files={"file": ("note.txt", b"audit log check", "text/plain")},
    )

    # Even if code explicitly logs a string containing Bearer/code, filter must redact it
    import logging

    logging.getLogger("quickdrop.audit").info(
        f"Authorization: Bearer {raw_token} setup?code={raw_code} key={container.config.local_admin_key}"
    )

    log_text = (logs_dir / "quickdrop.log").read_text(encoding="utf-8")
    assert raw_code not in log_text
    assert raw_token not in log_text
    assert container.config.local_admin_key not in log_text
