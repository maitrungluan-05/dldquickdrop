"""Settings, transfer history filtering, thumbnail generation, and safe deletion tests."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image


def test_settings_update_and_persistence(app_env: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    new_dir = app_env["received_dir"] / "custom_dest"

    upd = client.put(
        "/api/v1/settings",
        headers=admin_headers,
        json={
            "save_directory": str(new_dir),
            "port": 9100,
            "max_file_size_mb": 512,
            "notifications_enabled": False,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["port_changed"] is True

    got = client.get("/api/v1/settings", headers=admin_headers).json()["settings"]
    assert got["port"] == "9100"
    assert got["max_file_size_mb"] == "512"
    assert got["notifications_enabled"] == "false"
    assert Path(got["save_directory"]) == new_dir.resolve()


def test_transfer_history_filters_thumbnail_and_delete(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    buf = io.BytesIO()
    Image.new("RGB", (240, 180), (59, 130, 246)).save(buf, format="JPEG")
    jpg_bytes = buf.getvalue()

    up = client.post(
        "/api/v1/upload",
        headers=paired_device["auth_headers"],
        files=[
            ("file", ("beach_photo.jpg", jpg_bytes, "image/jpeg")),
            ("file", ("notes.txt", b"hello quickdrop", "text/plain")),
        ],
    )
    assert up.status_code == 200
    files = up.json()["files"]
    photo_id = next(f["id"] for f in files if f["category"] == "photos")

    # Filter by category and search query
    q_photos = client.get("/api/v1/transfers?category=photos&q=beach", headers=admin_headers).json()
    assert q_photos["total"] == 1
    assert q_photos["items"][0]["stored_filename"] == "beach_photo.jpg"

    # Thumbnail generated lazily
    thumb = client.get(f"/api/v1/files/{photo_id}/thumbnail", headers=admin_headers)
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"

    # Safe deletion removes file from disk and hides from active list
    deleted = client.delete(f"/api/v1/files/{photo_id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.json()["removed_from_disk"] is True

    after = client.get("/api/v1/transfers?category=photos", headers=admin_headers).json()
    assert after["total"] == 0


def test_custom_photos_directory_override_and_reset(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    custom_photos = tmp_path / "MyChosenPhotos"

    upd = client.put(
        "/api/v1/settings",
        headers=admin_headers,
        json={"photos_directory": str(custom_photos)},
    )
    assert upd.status_code == 200
    assert Path(upd.json()["settings"]["photos_directory"]) == custom_photos.resolve()

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (16, 185, 129)).save(buf, format="PNG")
    up = client.post(
        "/api/v1/upload",
        headers=paired_device["auth_headers"],
        files=[
            ("file", ("custom_pic.png", buf.getvalue(), "image/png")),
            ("file", ("doc.txt", b"stay in default Files", "text/plain")),
        ],
    )
    assert up.status_code == 200
    assert (custom_photos / "custom_pic.png").is_file()
    assert not (app_env["received_dir"] / "Photos" / "custom_pic.png").exists()
    assert (app_env["received_dir"] / "Files" / "doc.txt").is_file()

    photo_id = next(f["id"] for f in up.json()["files"] if f["category"] == "photos")
    del_resp = client.delete(f"/api/v1/files/{photo_id}", headers=admin_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["removed_from_disk"] is True
    assert not (custom_photos / "custom_pic.png").exists()

    # Reset back to default Photos directory
    reset_resp = client.put(
        "/api/v1/settings",
        headers=admin_headers,
        json={"photos_directory": ""},
    )
    assert reset_resp.status_code == 200
    assert reset_resp.json()["settings"]["photos_directory"] == ""


def test_push_notification_settings_validation_and_test_endpoint(
    app_env: dict[str, Any], paired_device: dict[str, Any], monkeypatch
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    # 1. Generate random private ntfy topic URL
    gen = client.post("/api/v1/settings/push/generate-topic", headers=admin_headers)
    assert gen.status_code == 200
    gen_data = gen.json()
    assert gen_data["push_topic_url"].startswith("https://ntfy.sh/dld-quickdrop-")
    assert gen_data["topic_name"].startswith("dld-quickdrop-")

    # 2. Invalid push URLs rejected with 400
    for bad_url in ("ftp://ntfy.sh/abc", "https://ntfy.sh/", "not-a-url", "https://ntfy.sh/bad space"):
        bad_resp = client.put(
            "/api/v1/settings",
            headers=admin_headers,
            json={"push_topic_url": bad_url},
        )
        assert bad_resp.status_code == 400
        assert bad_resp.json()["error"]["code"] == "INVALID_PUSH_TOPIC_URL"

    # 3. Valid topic URL & toggle persist cleanly
    topic_url = "https://ntfy.sh/dld-quickdrop-abcd1234abcd1234"
    upd = client.put(
        "/api/v1/settings",
        headers=admin_headers,
        json={"push_notify_enabled": True, "push_topic_url": topic_url},
    )
    assert upd.status_code == 200
    got = client.get("/api/v1/settings", headers=admin_headers).json()["settings"]
    assert got["push_notify_enabled"] == "true"
    assert got["push_topic_url"] == topic_url

    # Paired /auth/verify exposes topic name to authorized iPhone
    verify = client.get("/api/v1/auth/verify", headers=paired_device["auth_headers"])
    assert verify.status_code == 200
    assert verify.json()["push_notify_enabled"] is True
    assert verify.json()["push_topic_name"] == "dld-quickdrop-abcd1234abcd1234"

    # 4. Test Push endpoint sends HTTP POST with Title & Priority=high
    captured: list[dict[str, Any]] = []

    class _FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def _fake_urlopen(req, timeout=6.0):
        captured.append(
            {
                "url": req.full_url,
                "method": req.get_method(),
                "headers": {k.lower(): v for k, v in req.header_items()},
                "body": req.data.decode("utf-8"),
            }
        )
        return _FakeResp()

    monkeypatch.setattr("app.services.push_notifier.urllib.request.urlopen", _fake_urlopen)
    test_resp = client.post("/api/v1/settings/push/test", headers=admin_headers)
    assert test_resp.status_code == 200
    assert test_resp.json()["ok"] is True
    assert len(captured) == 1
    assert captured[0]["url"] == topic_url
    assert captured[0]["method"] == "POST"
    assert captured[0]["headers"]["title"] == "DLD QuickDrop"
    assert captured[0]["headers"]["priority"] == "high"

