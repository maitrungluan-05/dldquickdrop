"""Disk storage, atomic file commits, collision handling, and lazy thumbnails."""

from __future__ import annotations

import errno
import logging
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from app.core.config import AppConfig
from app.security.validator import ensure_within_directory

logger = logging.getLogger("quickdrop.storage")

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIF_ENABLED = True
except ImportError:
    HEIF_ENABLED = False

CATEGORY_FOLDERS = {
    "photos": "Photos",
    "videos": "Videos",
    "files": "Files",
}

MIN_FREE_DISK_BYTES = 100 * 1024 * 1024  # 100 MB safety margin


class DiskFullError(Exception):
    """Raised when disk free space is below the safety threshold or write fails with ENOSPC."""


class FileManager:
    """Manages safe file storage under configured received_dir."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._commit_lock = threading.Lock()
        self.ensure_storage_dirs()

    @property
    def save_dir(self) -> Path:
        return self.config.received_dir

    @property
    def incoming_dir(self) -> Path:
        return self.save_dir / ".incoming"

    def get_category_dir(self, category: str) -> Path:
        """Resolve destination folder for a given category, honoring custom photos_dir if set."""
        if category == "photos" and self.config.photos_dir is not None:
            return self.config.photos_dir.resolve()
        folder = CATEGORY_FOLDERS.get(category, "Files")
        return ensure_within_directory(self.save_dir, self.save_dir / folder)

    def ensure_storage_dirs(self) -> None:
        self.save_dir.mkdir(parents=True, exist_ok=True)
        self.incoming_dir.mkdir(parents=True, exist_ok=True)
        for cat in CATEGORY_FOLDERS:
            self.get_category_dir(cat).mkdir(parents=True, exist_ok=True)
        self.config.thumbs_dir.mkdir(parents=True, exist_ok=True)

    def check_disk_space(
        self, required_extra_bytes: int = 0, target_dir: Path | None = None
    ) -> None:
        self.ensure_storage_dirs()
        usage = shutil.disk_usage(target_dir or self.save_dir)
        needed = MIN_FREE_DISK_BYTES + max(0, required_extra_bytes)
        if usage.free < needed:
            raise DiskFullError(
                f"Insufficient disk space on destination drive ({usage.free // (1024 * 1024)} MB free)."
            )

    def create_temp_path(self) -> Path:
        self.incoming_dir.mkdir(parents=True, exist_ok=True)
        temp_path = self.incoming_dir / f"{uuid.uuid4().hex}.part"
        return ensure_within_directory(self.incoming_dir, temp_path)

    def commit_temp_file(self, temp_path: Path, category: str, sanitized_name: str) -> Path:
        """Atomically move a completed .part file into its categorized destination with collision suffixing."""
        dest_dir = self.get_category_dir(category)
        dest_dir.mkdir(parents=True, exist_ok=True)

        stem = Path(sanitized_name).stem
        suffix = Path(sanitized_name).suffix

        with self._commit_lock:
            candidate = ensure_within_directory(dest_dir, dest_dir / sanitized_name)
            counter = 1
            while candidate.exists():
                candidate_name = f"{stem} ({counter}){suffix}"
                candidate = ensure_within_directory(dest_dir, dest_dir / candidate_name)
                counter += 1

            try:
                os.replace(temp_path, candidate)
            except OSError as exc:
                if exc.errno != errno.EXDEV:
                    raise
                # Cross-drive move (e.g., D: -> C:): copy to hidden temp inside dest_dir then atomic replace
                dest_tmp = ensure_within_directory(dest_dir, dest_dir / f".{uuid.uuid4().hex}.tmp")
                try:
                    shutil.copyfile(temp_path, dest_tmp)
                    os.replace(dest_tmp, candidate)
                except Exception:
                    dest_tmp.unlink(missing_ok=True)
                    raise
                temp_path.unlink(missing_ok=True)
            return candidate

    def cleanup_temp_file(self, temp_path: Path | None) -> None:
        if temp_path is None:
            return
        try:
            resolved = ensure_within_directory(self.incoming_dir, temp_path)
            if resolved.is_file():
                resolved.unlink(missing_ok=True)
        except Exception as exc:
            logger.debug("Ignoring temp file cleanup error for %s: %s", temp_path, exc)

    def cleanup_stale_temp_files(self, max_age_seconds: int = 3600) -> int:
        """Remove abandoned .part files in .incoming older than max_age_seconds (0 removes all .part)."""
        if not self.incoming_dir.exists():
            return 0
        now = time.time()
        removed = 0
        for item in self.incoming_dir.iterdir():
            if item.is_file() and item.suffix == ".part":
                try:
                    age = now - item.stat().st_mtime
                    if max_age_seconds <= 0 or age >= max_age_seconds:
                        item.unlink(missing_ok=True)
                        removed += 1
                except OSError as exc:
                    logger.warning("Failed to remove stale temp file %s: %s", item.name, exc)
        return removed

    def delete_received_file(self, storage_path: str, file_id: str | None = None) -> bool:
        """Safely delete a received file if it resides inside save_dir or custom photos_dir."""
        target = Path(storage_path)
        if not target.exists():
            # Also remove cached thumbnail if any
            if file_id:
                (self.config.thumbs_dir / f"{file_id}.jpg").unlink(missing_ok=True)
            return False

        allowed_bases = [self.save_dir]
        if self.config.photos_dir is not None:
            allowed_bases.append(self.config.photos_dir)

        resolved: Path | None = None
        last_err: Exception | None = None
        for base in allowed_bases:
            try:
                resolved = ensure_within_directory(base, target)
                break
            except Exception as exc:
                last_err = exc
        if resolved is None:
            assert last_err is not None
            raise last_err

        resolved.unlink(missing_ok=True)
        if file_id:
            (self.config.thumbs_dir / f"{file_id}.jpg").unlink(missing_ok=True)
        return True

    def get_or_create_thumbnail(
        self, file_id: str, storage_path: str, max_size: tuple[int, int] = (160, 160)
    ) -> Path | None:
        """Lazily generate a small JPEG thumbnail in data/thumbs without modifying the original file."""
        thumb_path = self.config.thumbs_dir / f"{file_id}.jpg"
        if thumb_path.is_file():
            return thumb_path

        src = Path(storage_path)
        if not src.is_file():
            return None

        try:
            with Image.open(src) as img:
                img = ImageOps.exif_transpose(img)
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                elif img.mode == "L":
                    img = img.convert("RGB")
                img.thumbnail(max_size, Image.Resampling.LANCZOS)
                self.config.thumbs_dir.mkdir(parents=True, exist_ok=True)
                tmp_thumb = self.config.thumbs_dir / f"{file_id}.tmp.jpg"
                img.save(tmp_thumb, format="JPEG", quality=80)
                os.replace(tmp_thumb, thumb_path)
                return thumb_path
        except Exception as exc:
            logger.debug("Thumbnail skipped for %s: %s", src.name, exc)
            return None

    def get_storage_summary(self) -> dict[str, int | str]:
        self.ensure_storage_dirs()
        usage = shutil.disk_usage(self.save_dir)
        summary: dict[str, int | str] = {
            "save_directory": str(self.save_dir),
            "photos_directory": str(self.get_category_dir("photos")),
            "disk_total_bytes": int(usage.total),
            "disk_free_bytes": int(usage.free),
            "photos_bytes": 0,
            "photos_count": 0,
            "videos_bytes": 0,
            "videos_count": 0,
            "files_bytes": 0,
            "files_count": 0,
            "temp_bytes": 0,
            "temp_count": 0,
        }

        for cat in CATEGORY_FOLDERS:
            dir_path = self.get_category_dir(cat)
            total_b = 0
            count = 0
            if dir_path.is_dir():
                for entry in dir_path.iterdir():
                    if entry.is_file():
                        try:
                            total_b += entry.stat().st_size
                            count += 1
                        except OSError:
                            pass
            summary[f"{cat}_bytes"] = total_b
            summary[f"{cat}_count"] = count

        if self.incoming_dir.is_dir():
            temp_b = 0
            temp_c = 0
            for entry in self.incoming_dir.iterdir():
                if entry.is_file():
                    try:
                        temp_b += entry.stat().st_size
                        temp_c += 1
                    except OSError:
                        pass
            summary["temp_bytes"] = temp_b
            summary["temp_count"] = temp_c

        return summary
