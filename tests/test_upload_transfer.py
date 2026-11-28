"""Streaming file upload, categorization, collision, size limits, disk-full, and abort tests."""

from __future__ import annotations

import hashlib
import io
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from fastapi.testclient import TestClient
from PIL import Image


def _make_png_bytes(color: tuple[int, int, int] = (37, 99, 235)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


def test_single_and_multi_file_upload_exact_integrity(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]

    png_data = _make_png_bytes()
    mov_data = b"\x00\x00\x00\x14ftypqt  " + (b"V" * 4096)
    pdf_data = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"

    resp = client.post(
        "/api/v1/upload",
        headers=paired_device["auth_headers"],
        files=[
            ("file", ("IMG_001.png", png_data, "image/png")),
            ("file", ("CLIP_001.MOV", mov_data, "video/quicktime")),
            ("file", ("Report.pdf", pdf_data, "application/pdf")),
        ],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["completed_files"] == 3

    saved_png = received_dir / "Photos" / "IMG_001.png"
    saved_mov = received_dir / "Videos" / "CLIP_001.MOV"
    saved_pdf = received_dir / "Files" / "Report.pdf"

    assert saved_png.read_bytes() == png_data
    assert saved_mov.read_bytes() == mov_data
    assert saved_pdf.read_bytes() == pdf_data

    # Verify SHA-256 matches exact byte stream
    by_name = {f["stored_filename"]: f for f in body["files"]}
    assert by_name["IMG_001.png"]["sha256"] == hashlib.sha256(png_data).hexdigest()
    assert by_name["CLIP_001.MOV"]["sha256"] == hashlib.sha256(mov_data).hexdigest()
    assert by_name["Report.pdf"]["sha256"] == hashlib.sha256(pdf_data).hexdigest()


def test_raw_stream_large_file_upload(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]

    # 6 MB simulated MP4 video stream
    payload = b"\x00\x00\x00\x18ftypmp42" + (b"A" * (6 * 1024 * 1024))
    expected_sha = hashlib.sha256(payload).hexdigest()

    resp = client.post(
        "/api/v1/upload/raw",
        headers={
            **paired_device["auth_headers"],
            "X-Filename": "4K%20Sample%20Video.mp4",
            "Content-Type": "video/mp4",
        },
        content=payload,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["files"][0]["category"] == "videos"
    assert data["files"][0]["sha256"] == expected_sha
    saved = received_dir / "Videos" / data["files"][0]["stored_filename"]
    assert saved.stat().st_size == len(payload)


def test_duplicate_filename_collision_resolution(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]

    data1 = _make_png_bytes((255, 0, 0))
    data2 = _make_png_bytes((0, 255, 0))
    data3 = _make_png_bytes((0, 0, 255))

    for payload in (data1, data2, data3):
        r = client.post(
            "/api/v1/upload",
            headers=paired_device["auth_headers"],
            files={"file": ("holiday.png", payload, "image/png")},
        )
        assert r.status_code == 200

    assert (received_dir / "Photos" / "holiday.png").read_bytes() == data1
    assert (received_dir / "Photos" / "holiday (1).png").read_bytes() == data2
    assert (received_dir / "Photos" / "holiday (2).png").read_bytes() == data3


def test_max_file_size_enforced_and_temp_cleaned(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    container = app_env["container"]
    received_dir: Path = app_env["received_dir"]

    # Lower limit to 1 MB for test
    container.config.max_file_size_mb = 1
    oversized = b"\x00\x00\x00\x18ftypmp42" + (b"Z" * (1024 * 1024 + 4096))

    r = client.post(
        "/api/v1/upload",
        headers=paired_device["auth_headers"],
        files={"file": ("too_big.mp4", oversized, "video/mp4")},
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert not (received_dir / "Videos" / "too_big.mp4").exists()
    assert list((received_dir / ".incoming").glob("*.part")) == []


def test_disk_full_returns_507_and_leaves_no_partial_files(
    app_env: dict[str, Any], paired_device: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]

    class _FakeUsage(NamedTuple):
        total: int
        used: int
        free: int

    monkeypatch.setattr(shutil, "disk_usage", lambda _p: _FakeUsage(10**9, 10**9 - 1024, 1024))
    r = client.post(
        "/api/v1/upload",
        headers=paired_device["auth_headers"],
        files={"file": ("img.png", _make_png_bytes(), "image/png")},
    )
    assert r.status_code == 507
    assert r.json()["error"]["code"] == "DISK_FULL"
    assert list((received_dir / "Photos").iterdir()) == []
    assert list((received_dir / ".incoming").glob("*.part")) == []


def test_malformed_truncated_multipart_leaves_no_partial_file(
    app_env: dict[str, Any], paired_device: dict[str, Any]
) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]

    truncated_body = (
        b"--abc123\r\n"
        b'Content-Disposition: form-data; name="file"; filename="broken.png"\r\n'
        b"Content-Type: image/png\r\n\r\n"
        + _make_png_bytes()[:32]
        # Missing closing boundary -> malformed/aborted stream
    )
    r = client.post(
        "/api/v1/upload",
        headers={
            **paired_device["auth_headers"],
            "Content-Type": "multipart/form-data; boundary=abc123",
        },
        content=truncated_body,
    )
    assert r.status_code == 400
    assert list((received_dir / "Photos").iterdir()) == []
    assert list((received_dir / ".incoming").glob("*.part")) == []


def test_concurrent_uploads(app_env: dict[str, Any], paired_device: dict[str, Any]) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]
    payload = _make_png_bytes()

    def _send(idx: int) -> int:
        res = client.post(
            "/api/v1/upload",
            headers=paired_device["auth_headers"],
            files={"file": (f"burst_{idx}.png", payload, "image/png")},
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_send, range(10)))

    assert all(s == 200 for s in statuses)
    assert len(list((received_dir / "Photos").glob("burst_*.png"))) == 10
