"""Zalo-style Smart Image Compression processor for DLD QuickDrop."""

from __future__ import annotations

import hashlib
import logging
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

logger = logging.getLogger("quickdrop.image_processor")

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

COMPRESSIBLE_IMAGE_EXTENSIONS: set[str] = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".heif",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
}

_EXT_TO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


@dataclass
class CompressionResult:
    """Result of evaluating or compressing an image file."""

    output_path: Path
    filename: str
    extension: str
    mime_type: str
    original_size: int
    final_size: int
    sha256: str
    was_compressed: bool
    compression_ratio: float


def compute_file_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with open(file_path, "rb") as fp:
        while True:
            chunk = fp.read(256 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _has_real_alpha(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        extrema = rgba.getchannel("A").getextrema()
        return extrema[0] < 255
    return False


def compress_image_smart(
    src_path: Path,
    dest_dir: Path,
    sanitized_filename: str,
    max_edge: int = 2560,
    quality: int = 83,
) -> CompressionResult:
    """Compress eligible high-resolution images cleanly without visible quality loss.

    - Applies EXIF orientation before stripping bulky metadata.
    - Caps longest edge to `max_edge` (preserving aspect ratio).
    - Uses progressive optimized JPEG (or WebP when alpha transparency is present).
    - Keeps original untouched if not an eligible image or if compression wouldn't save bytes.
    """
    original_size = src_path.stat().st_size
    ext = Path(sanitized_filename).suffix.lower()
    orig_mime = _EXT_TO_MIME.get(ext, "application/octet-stream")

    if ext not in COMPRESSIBLE_IMAGE_EXTENSIONS:
        return CompressionResult(
            output_path=src_path,
            filename=sanitized_filename,
            extension=ext,
            mime_type=orig_mime,
            original_size=original_size,
            final_size=original_size,
            sha256=compute_file_sha256(src_path),
            was_compressed=False,
            compression_ratio=0.0,
        )

    dest_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(sanitized_filename).stem
    temp_out = dest_dir / f".opt_{uuid.uuid4().hex}.tmp"

    try:
        with Image.open(src_path) as raw_img:
            img = ImageOps.exif_transpose(raw_img)
            icc_profile = raw_img.info.get("icc_profile")
            if icc_profile and len(icc_profile) > 65536:
                icc_profile = None

            w, h = img.size
            longest = max(w, h)
            if longest > max_edge and longest > 0:
                scale = max_edge / float(longest)
                new_w = max(1, int(round(w * scale)))
                new_h = max(1, int(round(h * scale)))
                img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

            has_alpha = _has_real_alpha(img)
            if has_alpha or ext == ".webp":
                target_ext = ".webp"
                target_mime = "image/webp"
                out_img = img.convert("RGBA") if has_alpha else img.convert("RGB")
                save_kwargs: dict = {"format": "WEBP", "quality": quality, "method": 4}
                if icc_profile:
                    save_kwargs["icc_profile"] = icc_profile
                out_img.save(temp_out, **save_kwargs)
            else:
                target_ext = ".jpg"
                target_mime = "image/jpeg"
                out_img = img.convert("RGB") if img.mode != "RGB" else img
                save_kwargs = {
                    "format": "JPEG",
                    "quality": quality,
                    "optimize": True,
                    "progressive": True,
                    "subsampling": "4:2:0",
                }
                if icc_profile:
                    save_kwargs["icc_profile"] = icc_profile
                out_img.save(temp_out, **save_kwargs)

        compressed_size = temp_out.stat().st_size
        if compressed_size <= 0 or compressed_size >= original_size:
            temp_out.unlink(missing_ok=True)
            return CompressionResult(
                output_path=src_path,
                filename=sanitized_filename,
                extension=ext,
                mime_type=orig_mime,
                original_size=original_size,
                final_size=original_size,
                sha256=compute_file_sha256(src_path),
                was_compressed=False,
                compression_ratio=0.0,
            )

        out_name = f"{stem}{target_ext}"
        final_out = dest_dir / f".opt_{uuid.uuid4().hex}{target_ext}"
        os.replace(temp_out, final_out)
        ratio = round(max(0.0, 1.0 - (compressed_size / float(original_size))), 4)

        return CompressionResult(
            output_path=final_out,
            filename=out_name,
            extension=target_ext,
            mime_type=target_mime,
            original_size=original_size,
            final_size=compressed_size,
            sha256=compute_file_sha256(final_out),
            was_compressed=True,
            compression_ratio=ratio,
        )
    except Exception as exc:
        logger.warning("Smart compression skipped for %s (%s); keeping original.", sanitized_filename, exc)
        temp_out.unlink(missing_ok=True)
        return CompressionResult(
            output_path=src_path,
            filename=sanitized_filename,
            extension=ext,
            mime_type=orig_mime,
            original_size=original_size,
            final_size=original_size,
            sha256=compute_file_sha256(src_path),
            was_compressed=False,
            compression_ratio=0.0,
        )
