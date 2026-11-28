"""Bidirectional Windows -> iPhone transfer, approval, security, and download tests."""

from __future__ import annotations

import hashlib
import logging
import threading
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.test_image_compression import _make_rich_photo


def _pair_second_device(client: TestClient, admin_headers: dict[str, str], name: str) -> dict[str, Any]:
    sess = client.post("/api/v1/pairing/sessions", headers=admin_headers).json()
    claim = client.post(
        "/api/v1/pairing/claim",
        json={"code": sess["code"], "device_name": name, "device_type": "iPhone"},
    ).json()
    return {**claim, "auth_headers": {"Authorization": f"Bearer {claim['device_token']}"}}


def test_outbound_full_lifecycle_original_and_optimized(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    photo_path = tmp_path / "pc_highres.png"
    raw_photo = _make_rich_photo(photo_path, width=3000, height=2000)
    doc_path = tmp_path / "pc_notes.pdf"
    raw_doc = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"
    doc_path.write_bytes(raw_doc)

    # 1. Create outbound transfer in Optimized HD mode
    create_resp = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={
            "device_id": paired_device["device_id"],
            "file_paths": [str(photo_path), str(doc_path)],
            "quality_mode": "optimized",
        },
    )
    assert create_resp.status_code == 200
    tr = create_resp.json()["transfer"]
    assert tr["status"] == "pending"
    assert tr["direction"] == "pc_to_iphone"
    assert tr["total_files"] == 2
    assert tr["total_bytes"] < tr["original_total_bytes"]

    photo_file = next(f for f in tr["files"] if f["category"] == "photos")
    doc_file = next(f for f in tr["files"] if f["category"] == "files")
    assert photo_file["compression_ratio"] > 0.5
    assert doc_file["compression_ratio"] == 0.0  # Non-images remain untouched

    # 2. Download before accept must be blocked (403 APPROVAL_REQUIRED)
    early_dl = client.get(
        f"/api/v1/outbound/files/{doc_file['id']}/download",
        headers=paired_device["auth_headers"],
    )
    assert early_dl.status_code == 403

    # 3. Preview thumbnail allowed for owning paired device while pending
    prev = client.get(
        f"/api/v1/outbound/files/{photo_file['id']}/preview",
        headers=paired_device["auth_headers"],
    )
    assert prev.status_code == 200
    assert prev.headers["content-type"] == "image/jpeg"

    # 4. Unauthenticated download blocked
    assert client.get(f"/api/v1/outbound/files/{doc_file['id']}/download").status_code == 401

    # 5. Another paired device cannot view or accept this transfer
    other = _pair_second_device(client, admin_headers, "Other iPhone")
    assert (
        client.post(
            f"/api/v1/outbound/transfers/{tr['id']}/accept",
            headers=other["auth_headers"],
        ).status_code
        == 403
    )

    # 6. Owning iPhone accepts -> receives short-lived download token
    acc = client.post(
        f"/api/v1/outbound/transfers/{tr['id']}/accept",
        headers=paired_device["auth_headers"],
    )
    assert acc.status_code == 200
    dl_token = acc.json()["download_token"]
    assert dl_token.startswith("dlddl_")

    # 7. Download both files (one via dl_token, one via Bearer)
    dl_photo = client.get(
        f"/api/v1/outbound/files/{photo_file['id']}/download?dl_token={dl_token}"
    )
    assert dl_photo.status_code == 200
    assert hashlib.sha256(dl_photo.content).hexdigest() == photo_file["sha256"]
    assert len(dl_photo.content) < len(raw_photo)

    dl_doc = client.get(
        f"/api/v1/outbound/files/{doc_file['id']}/download",
        headers=paired_device["auth_headers"],
    )
    assert dl_doc.status_code == 200
    assert dl_doc.content == raw_doc

    # 8. Transfer now marked completed
    all_out = client.get("/api/v1/outbound/transfers/all", headers=admin_headers).json()["transfers"]
    done_tr = next(item for item in all_out if item["id"] == tr["id"])
    assert done_tr["status"] == "completed"
    assert done_tr["completed_files"] == 2

    # 9. Verify dl_token is redacted from logs
    logging.getLogger("quickdrop.audit").info(f"download?dl_token={dl_token}")
    log_text = (app_env["logs_dir"] / "quickdrop.log").read_text(encoding="utf-8")
    assert dl_token not in log_text


def test_outbound_decline_cancel_and_expired_token(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]
    container = app_env["container"]

    f1 = tmp_path / "sample.txt"
    f1.write_text("hello outbound", encoding="utf-8")

    # Decline flow
    t1 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(f1)]},
    ).json()["transfer"]
    dec = client.post(
        f"/api/v1/outbound/transfers/{t1['id']}/decline",
        headers=paired_device["auth_headers"],
    )
    assert dec.status_code == 200
    assert dec.json()["transfer"]["status"] == "declined"
    assert (
        client.get(
            f"/api/v1/outbound/files/{t1['files'][0]['id']}/download",
            headers=paired_device["auth_headers"],
        ).status_code
        == 403
    )

    # Cancel flow revokes download token immediately
    t2 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(f1)]},
    ).json()["transfer"]
    dl_token = client.post(
        f"/api/v1/outbound/transfers/{t2['id']}/accept",
        headers=paired_device["auth_headers"],
    ).json()["download_token"]
    can = client.post(
        f"/api/v1/outbound/transfers/{t2['id']}/cancel",
        headers=admin_headers,
    )
    assert can.status_code == 200
    assert can.json()["transfer"]["status"] == "cancelled"
    assert (
        client.get(
            f"/api/v1/outbound/files/{t2['files'][0]['id']}/download?dl_token={dl_token}"
        ).status_code
        == 401
    )

    # Expired download token rejected
    t3 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(f1)]},
    ).json()["transfer"]
    dl_token3 = client.post(
        f"/api/v1/outbound/transfers/{t3['id']}/accept",
        headers=paired_device["auth_headers"],
    ).json()["download_token"]
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    with container.repo.db.transaction() as conn:
        conn.execute("UPDATE download_tokens SET expires_at = ? WHERE transfer_id = ?;", (past, t3["id"]))
    assert (
        client.get(
            f"/api/v1/outbound/files/{t3['files'][0]['id']}/download?dl_token={dl_token3}"
        ).status_code
        == 401
    )


def test_outbound_blocks_executables(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    bad_exe = tmp_path / "payload.exe"
    bad_exe.write_bytes(b"MZ\x90\x00" + b"\x00" * 32)
    r = client.post(
        "/api/v1/outbound/transfers",
        headers=app_env["admin_headers"],
        json={"device_id": paired_device["device_id"], "file_paths": [str(bad_exe)]},
    )
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "BLOCKED_FILE_TYPE"


def test_outbound_shortcut_pull_one_tap(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    img_path = tmp_path / "one_tap.png"
    _make_rich_photo(img_path, width=1200, height=900)

    tr = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={
            "device_id": paired_device["device_id"],
            "file_paths": [str(img_path)],
            "quality_mode": "optimized",
        },
    ).json()["transfer"]

    # Another device gets 0 files
    other = _pair_second_device(client, admin_headers, "Other iPhone")
    empty_pull = client.post("/api/v1/outbound/shortcut/pull", headers=other["auth_headers"])
    assert empty_pull.status_code == 200
    assert empty_pull.json()["count"] == 0

    # Owning device pulls -> auto-accepts and gets flat download_url
    pull = client.post("/api/v1/outbound/shortcut/pull", headers=paired_device["auth_headers"])
    assert pull.status_code == 200
    body = pull.json()
    assert body["count"] == 1
    assert tr["id"] in body["approved_transfer_ids"]
    dl_url = body["files"][0]["download_url"]
    assert "/api/v1/outbound/files/" in dl_url
    assert "dl_token=" in dl_url

    # Immediately after shortcut pull (before downloading), status is accepted
    all_mid = client.get("/api/v1/outbound/transfers/all", headers=admin_headers).json()["transfers"]
    mid_tr = next(item for item in all_mid if item["id"] == tr["id"])
    assert mid_tr["status"] == "accepted"

    # Download using relative path + query token without extra headers
    rel_url = dl_url.split("/api/v1/", 1)[1]
    dl_resp = client.get(f"/api/v1/{rel_url}")
    assert dl_resp.status_code == 200
    assert len(dl_resp.content) == body["files"][0]["size_bytes"]

    # Transfer now marked completed
    all_out = client.get("/api/v1/outbound/transfers/all", headers=admin_headers).json()["transfers"]
    done = next(item for item in all_out if item["id"] == tr["id"])
    assert done["status"] == "completed"


def test_outbound_shortcut_pull_multi_batch_resume_and_unicode_filename(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    img1 = tmp_path / "batch1_a.png"
    img2 = tmp_path / "batch1_b.png"
    img3 = tmp_path / "ảnh_đẹp.png"
    _make_rich_photo(img1, width=600, height=400)
    _make_rich_photo(img2, width=600, height=400)
    _make_rich_photo(img3, width=600, height=400)

    tr1 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(img1), str(img2)]},
    ).json()["transfer"]
    tr2 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(img3)]},
    ).json()["transfer"]
    assert tr1["status"] == "pending"
    assert tr2["status"] == "pending"

    # Pull with explicit Host header preserves reachable request host in download_url
    pull1 = client.post(
        "/api/v1/outbound/shortcut/pull",
        headers={**paired_device["auth_headers"], "Host": "198.51.100.25:8765"},
    )
    assert pull1.status_code == 200
    body1 = pull1.json()
    assert body1["count"] == 3
    assert set(body1["approved_transfer_ids"]) == {tr1["id"], tr2["id"]}
    assert [f["filename"] for f in body1["files"]] == ["batch1_a.png", "batch1_b.png", "ảnh_đẹp.png"]
    assert all(f["download_url"].startswith("http://198.51.100.25:8765/api/v1/outbound/files/") for f in body1["files"])

    # Both pending transfers are immediately accepted before any file download starts
    all_after_pull = client.get("/api/v1/outbound/transfers/all", headers=admin_headers).json()["transfers"]
    by_id = {item["id"]: item for item in all_after_pull}
    assert by_id[tr1["id"]]["status"] == "accepted"
    assert by_id[tr2["id"]]["status"] == "accepted"

    # Download only the first file of tr1 -> tr1 becomes transferring (completed_files == 1)
    rel_0 = body1["files"][0]["download_url"].split("/api/v1/", 1)[1]
    assert client.get(f"/api/v1/{rel_0}").status_code == 200
    all_mid = client.get("/api/v1/outbound/transfers/all", headers=admin_headers).json()["transfers"]
    mid_tr1 = next(item for item in all_mid if item["id"] == tr1["id"])
    assert mid_tr1["status"] == "transferring"
    assert mid_tr1["completed_files"] == 1

    # Re-pull resumes remaining undownloaded files across transferring + accepted batches
    pull2 = client.post("/api/v1/outbound/shortcut/pull", headers=paired_device["auth_headers"])
    assert pull2.status_code == 200
    body2 = pull2.json()
    assert body2["count"] == 2
    assert [f["filename"] for f in body2["files"]] == ["batch1_b.png", "ảnh_đẹp.png"]

    for f_entry in body2["files"]:
        rel = f_entry["download_url"].split("/api/v1/", 1)[1]
        resp = client.get(f"/api/v1/{rel}")
        assert resp.status_code == 200
        assert len(resp.content) == f_entry["size_bytes"]
        assert "filename*=UTF-8''" in resp.headers["content-disposition"]

    # Both transfers are now completed, and a follow-up pull returns 0 files
    all_done = client.get("/api/v1/outbound/transfers/all", headers=admin_headers).json()["transfers"]
    done_by_id = {item["id"]: item for item in all_done}
    assert done_by_id[tr1["id"]]["status"] == "completed"
    assert done_by_id[tr1["id"]]["completed_files"] == 2
    assert done_by_id[tr2["id"]]["status"] == "completed"
    assert done_by_id[tr2["id"]]["completed_files"] == 1

    pull3 = client.post("/api/v1/outbound/shortcut/pull", headers=paired_device["auth_headers"])
    assert pull3.status_code == 200
    assert pull3.json()["count"] == 0


def test_outbound_push_notification_async_on_send_and_failure_isolation(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path, monkeypatch
) -> None:
    client: TestClient = app_env["client"]
    admin_headers = app_env["admin_headers"]

    secret_topic = "dld-quickdrop-secret99887766"
    topic_url = f"https://ntfy.sh/{secret_topic}"
    assert (
        client.put(
            "/api/v1/settings",
            headers=admin_headers,
            json={"push_notify_enabled": True, "push_topic_url": topic_url},
        ).status_code
        == 200
    )

    f1 = tmp_path / "clip_a.txt"
    f2 = tmp_path / "clip_b.txt"
    f1_bytes = b"A" * (600 * 1024)
    f2_bytes = b"B" * (448 * 1024)
    f1.write_bytes(f1_bytes)
    f2.write_bytes(f2_bytes)

    sent_event = threading.Event()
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
        sent_event.set()
        return _FakeResp()

    monkeypatch.setattr("app.services.push_notifier.urllib.request.urlopen", _fake_urlopen)

    resp1 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(f1), str(f2)]},
    )
    assert resp1.status_code == 200
    assert sent_event.wait(timeout=3.0)
    assert len(captured) == 1
    expected_mb = f"{(len(f1_bytes) + len(f2_bytes)) / (1024 * 1024):.2f}"
    assert captured[0]["url"] == topic_url
    assert captured[0]["method"] == "POST"
    assert captured[0]["headers"]["title"] == "DLD QuickDrop"
    assert captured[0]["headers"]["priority"] == "high"
    assert captured[0]["body"] == f"PC muốn gửi 2 file ({expected_mb} MB) cho bạn."

    # Toggle off -> no push sent
    client.put("/api/v1/settings", headers=admin_headers, json={"push_notify_enabled": False})
    resp2 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(f1)]},
    )
    assert resp2.status_code == 200
    threading.Event().wait(timeout=0.15)
    assert len(captured) == 1

    # Network failure does not break outbound transfer & secret topic path stays redacted in logs
    fail_event = threading.Event()

    def _failing_urlopen(_req, timeout=6.0):
        fail_event.set()
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("app.services.push_notifier.urllib.request.urlopen", _failing_urlopen)
    client.put("/api/v1/settings", headers=admin_headers, json={"push_notify_enabled": True})
    resp3 = client.post(
        "/api/v1/outbound/transfers",
        headers=admin_headers,
        json={"device_id": paired_device["device_id"], "file_paths": [str(f2)]},
    )
    assert resp3.status_code == 200
    assert resp3.json()["transfer"]["status"] == "pending"
    assert fail_event.wait(timeout=3.0)

    # Flush logging handlers and verify secret topic segment never appears in logs
    for handler in logging.getLogger("quickdrop").handlers:
        handler.flush()
    log_text = (app_env["logs_dir"] / "quickdrop.log").read_text(encoding="utf-8")
    assert secret_topic not in log_text

