"""Smart Image Compression unit and HTTP upload integration tests."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from app.services.image_processor import compress_image_smart


def _make_rich_photo(
    path: Path, width: int = 3600, height: int = 2700, orientation: int | None = None
) -> bytes:
    """Generate a high-resolution textured RGB image using pure Pillow (no numpy needed)."""
    r = Image.effect_noise((width, height), 45)
    g = Image.linear_gradient("L").resize((width, height))
    b = ImageChops.blend(r, g, 0.5)
    img = Image.merge("RGB", (r, g, b))

    buf = io.BytesIO()
    if orientation is not None:
        exif = img.getexif()
        exif[274] = orientation  # EXIF Orientation tag
        img.save(buf, format="JPEG", quality=98, exif=exif.tobytes())
    else:
        img.save(buf, format="PNG")
    raw = buf.getvalue()
    path.write_bytes(raw)
    return raw


def test_smart_compression_reduces_large_photo_and_preserves_orientation(tmp_path: Path) -> None:
    src = tmp_path / "large_4000_portrait.jpg"
    # Landscape 3200x1600 with EXIF orientation 6 (90 deg CW -> upright portrait -> scaled to max 2560)
    orig_bytes = _make_rich_photo(src, width=3200, height=1600, orientation=6)

    out_dir = tmp_path / "out"
    res = compress_image_smart(
        src_path=src,
        dest_dir=out_dir,
        sanitized_filename="large_4000_portrait.jpg",
        max_edge=2560,
        quality=83,
    )
    assert res.was_compressed is True
    assert res.final_size < len(orig_bytes)
    assert res.compression_ratio > 0.30

    with Image.open(res.output_path) as out_img:
        w, h = out_img.size
        assert max(w, h) <= 2560
        assert h > w  # Orientation 6 transposed properly into portrait!


def test_smart_compression_skips_non_images_and_anti_bloat(tmp_path: Path) -> None:
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.7 sample pdf content")
    r_pdf = compress_image_smart(pdf_path, tmp_path / "out", "doc.pdf")
    assert r_pdf.was_compressed is False
    assert r_pdf.output_path == pdf_path

    # Tiny solid-color image that compresses well already shouldn't bloat
    tiny = tmp_path / "tiny.jpg"
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (0, 0, 0)).save(buf, format="JPEG", quality=40)
    tiny.write_bytes(buf.getvalue())
    r_tiny = compress_image_smart(tiny, tmp_path / "out", "tiny.jpg", max_edge=2560, quality=90)
    assert r_tiny.final_size <= r_tiny.original_size


def test_iphone_upload_quality_modes_original_vs_optimized(
    app_env: dict[str, Any], paired_device: dict[str, Any], tmp_path: Path
) -> None:
    client: TestClient = app_env["client"]
    received_dir: Path = app_env["received_dir"]

    rich_png = _make_rich_photo(tmp_path / "raw_4k.png", width=3000, height=2000)

    # 1. Original mode preserves exact bytes
    r_orig = client.post(
        "/api/v1/upload?quality_mode=original",
        headers=paired_device["auth_headers"],
        files={"file": ("raw_orig.png", rich_png, "image/png")},
    )
    assert r_orig.status_code == 200
    f_orig = r_orig.json()["files"][0]
    assert f_orig["size_bytes"] == len(rich_png)
    assert f_orig["original_size_bytes"] == len(rich_png)
    assert f_orig["compression_ratio"] == 0.0
    assert (received_dir / "Photos" / f_orig["stored_filename"]).read_bytes() == rich_png

    # 2. Optimized mode compresses dramatically & records original vs final size
    r_opt = client.post(
        "/api/v1/upload?quality_mode=optimized",
        headers=paired_device["auth_headers"],
        files={"file": ("raw_opt.png", rich_png, "image/png")},
    )
    assert r_opt.status_code == 200
    f_opt = r_opt.json()["files"][0]
    assert f_opt["quality_mode"] == "optimized"
    assert f_opt["original_size_bytes"] == len(rich_png)
    assert f_opt["size_bytes"] < len(rich_png) * 0.4  # >60% size reduction
    assert f_opt["compression_ratio"] > 0.6
    assert f_opt["stored_filename"].endswith(".jpg")
