"""Outbound (Windows PC -> iPhone) transfer staging, approval, and authenticated download streaming."""

from __future__ import annotations

import logging
import secrets
import shutil
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator

from app.core.config import AppConfig
from app.core.events import EventBus
from app.database.repositories import QuickDropRepository
from app.security.tokens import hash_token
from app.security.validator import (
    FileValidationError,
    classify_extension,
    sanitize_filename,
    validate_file_header,
)
from app.services.image_processor import (
    COMPRESSIBLE_IMAGE_EXTENSIONS,
    compress_image_smart,
    compute_file_sha256,
)
from app.services.push_notifier import send_outbound_push_async
from app.storage.file_manager import FileManager

logger = logging.getLogger("quickdrop.outbound")


class OutboundError(Exception):
    """Structured error raised during outbound Windows -> iPhone transfers."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class OutboundService:
    """Manages outbound file staging, Smart Image Compression, iPhone approval, and streaming downloads."""

    def __init__(
        self,
        config: AppConfig,
        repo: QuickDropRepository,
        file_manager: FileManager,
        events: EventBus,
    ) -> None:
        self.config = config
        self.repo = repo
        self.file_manager = file_manager
        self.events = events

    def _staging_dir(self, transfer_id: str) -> Path:
        return (self.config.outbound_dir / transfer_id).resolve()

    def cleanup_staging(self, transfer_id: str) -> None:
        stage_dir = self._staging_dir(transfer_id)
        if stage_dir.is_dir():
            shutil.rmtree(stage_dir, ignore_errors=True)

    def create_outbound_transfer(
        self,
        device_id: str,
        file_paths: list[str],
        quality_mode: str | None = None,
    ) -> dict[str, Any]:
        if not file_paths:
            raise OutboundError("NO_FILES", "Select at least one file to send.", status_code=400)

        device = self.repo.get_device_by_id(device_id)
        if device is None:
            raise OutboundError("DEVICE_NOT_FOUND", "Target device does not exist.", status_code=404)
        if int(device["is_revoked"]) == 1:
            raise OutboundError(
                "DEVICE_REVOKED",
                "Target device has been revoked. Pair it again first.",
                status_code=403,
            )
        if int(device["is_connected"]) == 0:
            raise OutboundError(
                "DEVICE_DISCONNECTED",
                "Target device is disconnected. Reconnect it in Devices first.",
                status_code=403,
            )

        mode = (quality_mode or self.config.default_quality_mode).strip().lower()
        if mode not in ("original", "optimized"):
            mode = "original"

        transfer_id = str(uuid.uuid4())
        stage_dir = self._staging_dir(transfer_id)
        files_meta: list[dict[str, Any]] = []
        original_total_bytes = 0
        final_total_bytes = 0

        try:
            for raw_path in file_paths:
                src = Path(raw_path).expanduser().resolve()
                if not src.is_file():
                    raise OutboundError(
                        "FILE_NOT_FOUND",
                        f"Selected file does not exist: {raw_path}",
                        status_code=400,
                    )

                sanitized = sanitize_filename(src.name)
                try:
                    category, ext = classify_extension(sanitized)
                    with open(src, "rb") as fp:
                        header = fp.read(64)
                    validate_file_header(header, ext)
                except FileValidationError as exc:
                    raise OutboundError(exc.code, exc.message, status_code=exc.status_code) from exc

                orig_size = src.stat().st_size
                if self.config.max_file_size_bytes > 0 and orig_size > self.config.max_file_size_bytes:
                    raise OutboundError(
                        "FILE_TOO_LARGE",
                        f"File '{src.name}' exceeds max limit ({self.config.max_file_size_mb} MB).",
                        status_code=413,
                    )

                file_id = str(uuid.uuid4())
                if (
                    mode == "optimized"
                    and category == "photos"
                    and ext in COMPRESSIBLE_IMAGE_EXTENSIONS
                ):
                    stage_dir.mkdir(parents=True, exist_ok=True)
                    comp = compress_image_smart(
                        src_path=src,
                        dest_dir=stage_dir,
                        sanitized_filename=sanitized,
                        max_edge=self.config.compression_max_edge,
                        quality=self.config.compression_jpeg_quality,
                    )
                    stored_name = comp.filename
                    storage_path = str(comp.output_path)
                    final_size = comp.final_size
                    mime = comp.mime_type
                    final_ext = comp.extension
                    ratio = comp.compression_ratio
                    sha256 = comp.sha256
                else:
                    stored_name = sanitized
                    storage_path = str(src)
                    final_size = orig_size
                    mime = "application/octet-stream"
                    final_ext = ext
                    ratio = 0.0
                    sha256 = compute_file_sha256(src)

                original_total_bytes += orig_size
                final_total_bytes += final_size
                files_meta.append(
                    {
                        "id": file_id,
                        "original_filename": src.name,
                        "stored_filename": stored_name,
                        "category": category,
                        "mime_type": mime,
                        "extension": final_ext,
                        "original_size_bytes": orig_size,
                        "size_bytes": final_size,
                        "compression_ratio": ratio,
                        "sha256": sha256,
                        "storage_path": storage_path,
                    }
                )
        except Exception:
            self.cleanup_staging(transfer_id)
            raise

        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
        transfer = self.repo.create_outbound_transfer(
            transfer_id=transfer_id,
            device_id=device_id,
            source_device=self.config.server_name,
            destination_device=device["name"],
            quality_mode=mode,
            total_files=len(files_meta),
            original_total_bytes=original_total_bytes,
            total_bytes=final_total_bytes,
            expires_at=expires_at,
            files_meta=files_meta,
        )

        logger.info(
            "Created outbound transfer %s to %s (%d files, mode=%s, %d -> %d bytes)",
            transfer_id,
            device["name"],
            len(files_meta),
            mode,
            original_total_bytes,
            final_total_bytes,
        )
        self.events.publish("outbound_transfer_created", {"transfer": transfer, "device_id": device_id})
        if self.config.push_notify_enabled and self.config.push_topic_url.strip():
            send_outbound_push_async(
                topic_url=self.config.push_topic_url,
                file_count=len(files_meta),
                total_bytes=final_total_bytes,
            )
        return transfer

    def list_for_device(self, device_id: str) -> list[dict[str, Any]]:
        return self.repo.list_outbound_transfers(device_id=device_id, limit=50)

    def pull_pending_for_shortcut(self, device: dict[str, Any], base_url: str) -> dict[str, Any]:
        """Treat Shortcut pull as explicit approval for pending/in-progress transfers and return download URLs."""
        transfers = self.repo.list_outbound_transfers(device_id=device["id"], limit=50)
        flat_files: list[dict[str, Any]] = []
        approved_transfer_ids: list[str] = []

        for tr in reversed(transfers):
            if tr["status"] not in ("pending", "accepted", "transferring"):
                continue
            try:
                accepted_info = self.accept_transfer(tr["id"], device)
            except OutboundError:
                continue
            accepted_tr = accepted_info["transfer"]
            dl_token = accepted_info["download_token"]
            added_from_tr = 0
            for f in accepted_tr.get("files") or []:
                if f["status"] in ("completed", "declined", "cancelled", "deleted"):
                    continue
                flat_files.append(
                    {
                        "id": f["id"],
                        "transfer_id": tr["id"],
                        "filename": f["stored_filename"],
                        "category": f["category"],
                        "size_bytes": f["size_bytes"],
                        "download_url": (
                            f"{base_url}/api/v1/outbound/files/{f['id']}/download?dl_token={dl_token}"
                        ),
                    }
                )
                added_from_tr += 1
            if added_from_tr > 0:
                approved_transfer_ids.append(tr["id"])

        logger.info(
            "Shortcut pull by %s (%s): approved/ready %d transfer(s), returning %d file(s)",
            device["name"],
            device["id"],
            len(approved_transfer_ids),
            len(flat_files),
        )

        if not flat_files:
            return {
                "count": 0,
                "server_name": self.config.server_name,
                "files": [],
                "approved_transfer_ids": [],
                "message": "No pending files from Windows PC.",
            }

        return {
            "count": len(flat_files),
            "server_name": self.config.server_name,
            "files": flat_files,
            "approved_transfer_ids": approved_transfer_ids,
            "message": f"Ready to download {len(flat_files)} file(s).",
        }

    def list_all(self) -> list[dict[str, Any]]:
        return self.repo.list_outbound_transfers(device_id=None, limit=100)

    def _require_owned_transfer(self, transfer_id: str, device: dict[str, Any]) -> dict[str, Any]:
        self.repo.expire_stale_outbound_transfers()
        transfer = self.repo.get_transfer_by_id(transfer_id)
        if transfer is None or transfer["direction"] != "pc_to_iphone":
            raise OutboundError("TRANSFER_NOT_FOUND", "Transfer not found.", status_code=404)
        if transfer["device_id"] != device["id"]:
            raise OutboundError(
                "TRANSFER_FORBIDDEN",
                "This transfer belongs to a different device.",
                status_code=403,
            )
        return transfer

    def accept_transfer(self, transfer_id: str, device: dict[str, Any]) -> dict[str, Any]:
        transfer = self._require_owned_transfer(transfer_id, device)
        if transfer["status"] in ("declined", "cancelled", "failed"):
            raise OutboundError(
                "TRANSFER_CLOSED",
                f"Cannot accept transfer in '{transfer['status']}' state.",
                status_code=409,
            )

        if transfer["status"] == "pending":
            updated = self.repo.update_outbound_transfer_status(
                transfer_id, new_status="accepted", file_status="accepted"
            )
            assert updated is not None
            transfer = updated
            self.events.publish(
                "outbound_transfer_accepted",
                {"transfer": transfer, "device_id": device["id"]},
            )

        raw_dl_token = f"dlddl_{secrets.token_urlsafe(24)}"
        token_info = self.repo.create_download_token(
            token_hash=hash_token(raw_dl_token),
            transfer_id=transfer_id,
            device_id=device["id"],
            ttl_seconds=600,
        )
        return {
            "transfer": transfer,
            "download_token": raw_dl_token,
            "download_token_expires_at": token_info["expires_at"],
        }

    def decline_transfer(self, transfer_id: str, device: dict[str, Any]) -> dict[str, Any]:
        transfer = self._require_owned_transfer(transfer_id, device)
        if transfer["status"] in ("completed", "cancelled"):
            raise OutboundError(
                "TRANSFER_CLOSED",
                f"Cannot decline transfer in '{transfer['status']}' state.",
                status_code=409,
            )
        updated = self.repo.update_outbound_transfer_status(
            transfer_id,
            new_status="declined",
            file_status="declined",
            error_message="Declined by iPhone user.",
        )
        self.repo.revoke_download_tokens_for_transfer(transfer_id)
        self.cleanup_staging(transfer_id)
        assert updated is not None
        self.events.publish(
            "outbound_transfer_declined",
            {"transfer": updated, "device_id": device["id"]},
        )
        return updated

    def cancel_transfer(self, transfer_id: str) -> dict[str, Any]:
        transfer = self.repo.get_transfer_by_id(transfer_id)
        if transfer is None or transfer["direction"] != "pc_to_iphone":
            raise OutboundError("TRANSFER_NOT_FOUND", "Transfer not found.", status_code=404)
        if transfer["status"] in ("completed", "declined"):
            raise OutboundError(
                "TRANSFER_CLOSED",
                f"Cannot cancel transfer in '{transfer['status']}' state.",
                status_code=409,
            )
        updated = self.repo.update_outbound_transfer_status(
            transfer_id,
            new_status="cancelled",
            file_status="cancelled",
            error_message="Cancelled from Windows PC.",
        )
        self.repo.revoke_download_tokens_for_transfer(transfer_id)
        self.cleanup_staging(transfer_id)
        assert updated is not None
        self.events.publish(
            "outbound_transfer_cancelled",
            {"transfer": updated, "device_id": transfer["device_id"]},
        )
        return updated

    def resolve_authorized_preview(self, file_id: str, device: dict[str, Any]) -> Path | None:
        file_rec = self.repo.get_file_by_id(file_id)
        if file_rec is None or file_rec["direction"] != "pc_to_iphone":
            raise OutboundError("FILE_NOT_FOUND", "File not found.", status_code=404)
        if file_rec["device_id"] != device["id"]:
            raise OutboundError("FORBIDDEN", "Not authorized for this file.", status_code=403)
        transfer = self.repo.get_transfer_by_id(file_rec["transfer_id"])
        if not transfer or transfer["status"] in ("declined", "cancelled"):
            raise OutboundError("TRANSFER_CLOSED", "Transfer is no longer available.", status_code=410)
        if file_rec["category"] != "photos":
            return None
        return self.file_manager.get_or_create_thumbnail(
            file_id=file_id,
            storage_path=file_rec["storage_path"],
            max_size=(220, 220),
        )

    def resolve_authorized_download(
        self,
        file_id: str,
        device: dict[str, Any] | None,
        dl_token: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any], Path]:
        file_rec = self.repo.get_file_by_id(file_id)
        if file_rec is None or file_rec["direction"] != "pc_to_iphone":
            raise OutboundError("FILE_NOT_FOUND", "Outbound file not found.", status_code=404)

        transfer = self.repo.get_transfer_by_id(file_rec["transfer_id"])
        if transfer is None:
            raise OutboundError("TRANSFER_NOT_FOUND", "Transfer not found.", status_code=404)

        authorized = False
        if device is not None and device["id"] == file_rec["device_id"]:
            authorized = True
        elif dl_token:
            token_row = self.repo.validate_download_token(
                token_hash=hash_token(dl_token.strip()),
                transfer_id=transfer["id"],
                file_id=file_id,
            )
            if token_row is not None and token_row["device_id"] == file_rec["device_id"]:
                authorized = True

        if not authorized:
            raise OutboundError(
                "UNAUTHORIZED_DOWNLOAD",
                "Valid device authentication or download token is required.",
                status_code=401,
            )

        if transfer["status"] not in ("accepted", "transferring", "completed"):
            raise OutboundError(
                "APPROVAL_REQUIRED",
                f"Transfer must be accepted on iPhone before downloading (current: {transfer['status']}).",
                status_code=403,
            )

        file_path = Path(file_rec["storage_path"]).resolve()
        if not file_path.is_file():
            raise OutboundError(
                "SOURCE_MISSING",
                "Source file is no longer available on the Windows PC.",
                status_code=410,
            )
        return transfer, file_rec, file_path

    async def stream_file_chunks(
        self,
        transfer: dict[str, Any],
        file_rec: dict[str, Any],
        file_path: Path,
    ) -> AsyncIterator[bytes]:
        transfer_id = transfer["id"]
        file_id = file_rec["id"]
        total_size = int(file_rec["size_bytes"]) or file_path.stat().st_size

        self.repo.update_outbound_file_progress(file_id, status="transferring")
        self.repo.recompute_outbound_transfer_completion(transfer_id)

        started_at = time.monotonic()
        last_emit = 0.0
        sent = 0
        chunk_size = 64 * 1024

        try:
            with open(file_path, "rb") as fp:
                while True:
                    # Abort stream cleanly if transfer was cancelled mid-download on PC
                    latest = self.repo.get_transfer_by_id(transfer_id)
                    if latest and latest["status"] in ("cancelled", "declined"):
                        raise OutboundError("TRANSFER_CANCELLED", "Transfer cancelled.", status_code=499)

                    chunk = fp.read(chunk_size)
                    if not chunk:
                        break
                    sent += len(chunk)
                    now = time.monotonic()
                    if (now - last_emit) >= 0.2 or sent >= total_size:
                        last_emit = now
                        speed_bps = sent / max(0.001, now - started_at)
                        self.events.publish(
                            "outbound_progress",
                            {
                                "transfer_id": transfer_id,
                                "file_id": file_id,
                                "device_id": transfer["device_id"],
                                "filename": file_rec["stored_filename"],
                                "bytes_sent": sent,
                                "total_bytes": total_size,
                                "speed_bps": speed_bps,
                            },
                        )
                    yield chunk

            elapsed = max(0.001, time.monotonic() - started_at)
            final_speed = sent / elapsed
            self.repo.update_outbound_file_progress(
                file_id, status="completed", speed_bps=final_speed
            )
            updated_transfer = self.repo.recompute_outbound_transfer_completion(transfer_id)
            self.events.publish(
                "outbound_file_completed",
                {
                    "transfer_id": transfer_id,
                    "file_id": file_id,
                    "device_id": transfer["device_id"],
                    "filename": file_rec["stored_filename"],
                    "size_bytes": sent,
                    "speed_bps": final_speed,
                },
            )
            if updated_transfer and updated_transfer["status"] == "completed":
                self.events.publish(
                    "outbound_transfer_completed",
                    {"transfer": updated_transfer, "device_id": transfer["device_id"]},
                )
        except Exception as exc:
            logger.warning("Outbound download interrupted for %s: %s", file_id, exc)
            latest = self.repo.get_transfer_by_id(transfer_id)
            if latest and latest["status"] not in ("cancelled", "declined"):
                self.repo.update_outbound_file_progress(
                    file_id, status="failed", error_message="Download interrupted before completion."
                )
            raise
