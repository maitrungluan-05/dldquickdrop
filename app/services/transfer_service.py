"""Streaming multipart & raw binary upload service with smart image compression and atomic storage."""

from __future__ import annotations

import asyncio
import errno
import hashlib
import logging
import re
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

from fastapi import Request
from python_multipart.multipart import MultipartParseError, MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect

from app.core.config import AppConfig
from app.core.events import EventBus
from app.database.repositories import QuickDropRepository
from app.security.validator import (
    BLOCKED_EXTENSIONS,
    MIME_TO_EXTENSION,
    FileValidationError,
    resolve_upload_file_meta,
    sanitize_filename,
    validate_file_header,
)
from app.services.image_processor import COMPRESSIBLE_IMAGE_EXTENSIONS, compress_image_smart
from app.storage.file_manager import DiskFullError, FileManager

logger = logging.getLogger("quickdrop.transfer")


class TransferError(Exception):
    """Structured error raised during file transfer processing."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


_FILE_FIELD_NAMES = {
    "file",
    "files",
    "file[]",
    "files[]",
    "media",
    "photo",
    "photos",
    "video",
    "videos",
    "upload",
    "data",
}
_BINARY_MIME_PREFIXES = ("image/", "video/", "audio/")
_BINARY_MIME_EXACT = {
    "application/pdf",
    "application/zip",
    "application/x-zip-compressed",
    "application/octet-stream",
}


_FILENAME_STAR_RE = re.compile(r"filename\*\s*=\s*(?:\"([^\"]+)\"|([^;\s]+))", re.IGNORECASE)


def _extract_disposition_filename(disp_params: dict[bytes, bytes], disp_raw: bytes = b"") -> str:
    """Decode RFC 5987 filename* (quoted or unquoted) or standard filename parameter."""
    if disp_raw:
        disp_text = disp_raw.decode("utf-8", errors="replace")
        m = _FILENAME_STAR_RE.search(disp_text)
        if m:
            raw_ext = (m.group(1) or m.group(2) or "").strip()
            if "''" in raw_ext:
                _charset, _, encoded = raw_ext.partition("''")
                return urllib.parse.unquote(encoded)
            return urllib.parse.unquote(raw_ext)
    if b"filename*" in disp_params:
        raw_ext = disp_params[b"filename*"].decode("utf-8", errors="replace").strip()
        if "''" in raw_ext:
            _charset, _, encoded = raw_ext.partition("''")
            return urllib.parse.unquote(encoded)
        return urllib.parse.unquote(raw_ext)
    if b"filename" in disp_params:
        return disp_params[b"filename"].decode("utf-8", errors="replace")
    return ""


@dataclass
class _ActivePartState:
    is_file: bool = False
    field_name: str = ""
    file_id: str = ""
    original_filename: str = ""
    sanitized_filename: str = ""
    category: str = "files"
    extension: str = ""
    mime_type: str = "application/octet-stream"
    needs_header_classification: bool = False
    temp_path: Path | None = None
    fp: BinaryIO | None = None
    hasher: Any = field(default_factory=hashlib.sha256)
    bytes_written: int = 0
    header_probe: bytearray = field(default_factory=bytearray)
    header_validated: bool = False
    started_at: float = field(default_factory=time.monotonic)
    last_emit_at: float = 0.0
    text_chunks: list[bytes] = field(default_factory=list)


def _normalize_quality_mode(raw: str | None, fallback: str) -> str:
    val = (raw or "").strip().lower()
    if val in ("optimized", "hd", "compressed"):
        return "optimized"
    if val == "original":
        return "original"
    return "optimized" if fallback == "optimized" else "original"


class TransferService:
    """Handles streaming multipart and raw binary uploads safely."""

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
        self._semaphore = asyncio.Semaphore(max(1, config.max_concurrent_uploads))

    def refresh_concurrency_limit(self) -> None:
        self._semaphore = asyncio.Semaphore(max(1, self.config.max_concurrent_uploads))

    def _resolve_request_quality_mode(self, request: Request) -> str:
        raw = (
            request.query_params.get("quality_mode")
            or request.headers.get("x-quality-mode")
        )
        return _normalize_quality_mode(raw, self.config.default_quality_mode)

    def _emit_progress(
        self,
        part: _ActivePartState,
        device_name: str,
        total_hint: int | None = None,
        force: bool = False,
    ) -> None:
        now = time.monotonic()
        if not force and (now - part.last_emit_at) < 0.2:
            return
        part.last_emit_at = now
        elapsed = max(0.001, now - part.started_at)
        speed_bps = part.bytes_written / elapsed
        self.events.publish(
            "transfer_progress",
            {
                "file_id": part.file_id,
                "filename": part.sanitized_filename,
                "category": part.category,
                "device_name": device_name,
                "bytes_received": part.bytes_written,
                "total_bytes_hint": total_hint,
                "speed_bps": speed_bps,
            },
        )

    def _open_part_file(
        self,
        part: _ActivePartState,
        transfer_id: str,
        device_id: str,
        quality_mode: str,
    ) -> None:
        self.file_manager.check_disk_space()
        dest_dir = self.file_manager.get_category_dir(part.category)
        if dest_dir != self.file_manager.save_dir:
            self.file_manager.check_disk_space(target_dir=dest_dir)
        temp_path = self.file_manager.create_temp_path()
        part.temp_path = temp_path
        part.fp = open(temp_path, "wb")
        self.repo.create_file_record(
            file_id=part.file_id,
            transfer_id=transfer_id,
            device_id=device_id,
            original_filename=part.original_filename,
            stored_filename=part.sanitized_filename,
            category=part.category,
            mime_type=part.mime_type,
            extension=part.extension,
            storage_path=str(temp_path),
            direction="iphone_to_pc",
            quality_mode=quality_mode,
        )
        self.events.publish(
            "transfer_started",
            {
                "file_id": part.file_id,
                "transfer_id": transfer_id,
                "filename": part.sanitized_filename,
                "category": part.category,
                "direction": "iphone_to_pc",
            },
        )

    def _finalize_part_classification(self, part: _ActivePartState) -> None:
        if not part.needs_header_classification:
            return
        stem_hint = Path(part.sanitized_filename).stem or part.original_filename
        sanitized, category, ext = resolve_upload_file_meta(
            stem_hint,
            part.mime_type,
            bytes(part.header_probe),
        )
        part.sanitized_filename = sanitized
        part.category = category
        part.extension = ext
        part.needs_header_classification = False

    def _write_part_chunk(
        self,
        part: _ActivePartState,
        chunk: bytes,
        device_name: str,
        total_hint: int | None = None,
    ) -> None:
        if not chunk:
            return

        new_size = part.bytes_written + len(chunk)
        max_bytes = self.config.max_file_size_bytes
        if max_bytes > 0 and new_size > max_bytes:
            raise TransferError(
                "FILE_TOO_LARGE",
                f"File '{part.original_filename or part.sanitized_filename}' exceeds maximum allowed size of {self.config.max_file_size_mb} MB.",
                status_code=413,
            )

        if not part.header_validated:
            needed = 64 - len(part.header_probe)
            if needed > 0:
                part.header_probe.extend(chunk[:needed])
            if len(part.header_probe) >= 16:
                self._finalize_part_classification(part)
                validate_file_header(bytes(part.header_probe), part.extension)
                part.header_validated = True

        assert part.fp is not None
        try:
            part.fp.write(chunk)
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise DiskFullError("Destination drive ran out of space while saving file.") from exc
            raise

        part.hasher.update(chunk)
        part.bytes_written = new_size
        self._emit_progress(part, device_name=device_name, total_hint=total_hint)

    def _close_staged_part(self, part: _ActivePartState) -> None:
        self._finalize_part_classification(part)
        if not part.header_validated and part.header_probe:
            validate_file_header(bytes(part.header_probe), part.extension)
            part.header_validated = True
        if part.fp is not None:
            part.fp.flush()
            part.fp.close()
            part.fp = None

    async def _finalize_and_commit_part(
        self,
        part: _ActivePartState,
        device: dict[str, Any],
        quality_mode: str,
    ) -> dict[str, Any]:
        assert part.temp_path is not None
        original_size = part.bytes_written
        commit_source = part.temp_path
        commit_name = part.sanitized_filename
        final_mime = part.mime_type
        final_ext = part.extension
        final_size = original_size
        final_sha = part.hasher.hexdigest()
        ratio = 0.0

        if (
            quality_mode == "optimized"
            and part.category == "photos"
            and part.extension in COMPRESSIBLE_IMAGE_EXTENSIONS
        ):
            comp = await asyncio.to_thread(
                compress_image_smart,
                part.temp_path,
                self.file_manager.incoming_dir,
                part.sanitized_filename,
                self.config.compression_max_edge,
                self.config.compression_jpeg_quality,
            )
            if comp.was_compressed:
                self.file_manager.cleanup_temp_file(part.temp_path)
                part.temp_path = comp.output_path
                commit_source = comp.output_path
                commit_name = comp.filename
                final_mime = comp.mime_type
                final_ext = comp.extension
                final_size = comp.final_size
                final_sha = comp.sha256
                ratio = comp.compression_ratio

        final_path = self.file_manager.commit_temp_file(
            temp_path=commit_source,
            category=part.category,
            sanitized_name=commit_name,
        )
        part.temp_path = None

        elapsed = max(0.001, time.monotonic() - part.started_at)
        speed_bps = original_size / elapsed

        record = self.repo.complete_file_record(
            file_id=part.file_id,
            stored_filename=final_path.name,
            storage_path=str(final_path),
            size_bytes=final_size,
            sha256=final_sha,
            transfer_speed_bps=speed_bps,
            original_size_bytes=original_size,
            quality_mode=quality_mode,
            compression_ratio=ratio,
            mime_type=final_mime,
            extension=final_ext,
            category=part.category,
        )
        self.events.publish(
            "file_completed",
            {
                "file_id": record["id"],
                "transfer_id": record["transfer_id"],
                "direction": "iphone_to_pc",
                "filename": record["stored_filename"],
                "original_filename": record["original_filename"],
                "category": record["category"],
                "original_size_bytes": record["original_size_bytes"],
                "size_bytes": record["size_bytes"],
                "quality_mode": quality_mode,
                "compression_ratio": ratio,
                "speed_bps": speed_bps,
                "device_name": device["name"],
                "storage_path": record["storage_path"],
            },
        )
        return record

    def _abort_part(self, part: _ActivePartState | None, status: str, error_message: str) -> None:
        if part is None:
            return
        if part.fp is not None:
            try:
                part.fp.close()
            except OSError:
                pass
            part.fp = None
        if part.temp_path is not None:
            self.file_manager.cleanup_temp_file(part.temp_path)
            part.temp_path = None
        if part.is_file and part.file_id:
            self.repo.fail_file_record(
                file_id=part.file_id,
                status=status,
                error_message=error_message,
                size_bytes=part.bytes_written,
            )
            self.events.publish(
                "file_failed",
                {
                    "file_id": part.file_id,
                    "filename": part.sanitized_filename or part.original_filename,
                    "status": status,
                    "error": error_message,
                },
            )

    async def handle_multipart_upload(
        self,
        request: Request,
        device: dict[str, Any],
        client_ip: str,
    ) -> dict[str, Any]:
        """Parse multipart/form-data incrementally from request.stream() without buffering files in RAM."""
        content_type = request.headers.get("content-type", "")
        ctype_bytes, params = parse_options_header(content_type)
        if ctype_bytes != b"multipart/form-data" or b"boundary" not in params:
            raise TransferError(
                "INVALID_CONTENT_TYPE",
                "Expected multipart/form-data with boundary.",
                status_code=400,
            )

        boundary = params[b"boundary"]
        content_length_hdr = request.headers.get("content-length")
        content_length_hint: int | None = None
        if content_length_hdr and content_length_hdr.isdigit():
            content_length_hint = int(content_length_hdr)

        source_hdr = request.headers.get("x-source", "shortcut").strip()[:32] or "shortcut"
        batch_key = request.headers.get("x-batch-id", "").strip()[:64] or None
        resolved_quality = self._resolve_request_quality_mode(request)

        async with self._semaphore:
            transfer = self.repo.create_transfer(
                device_id=device["id"],
                source=source_hdr,
                client_ip=client_ip,
                batch_key=batch_key,
                direction="iphone_to_pc",
                source_device=device["name"],
                destination_device=self.config.server_name,
                quality_mode=resolved_quality,
            )
            transfer_id = transfer["id"]
            staged_parts: list[_ActivePartState] = []
            completed_records: list[dict[str, Any]] = []
            current_part: _ActivePartState | None = None
            current_headers: dict[bytes, bytes] = {}
            cur_header_field = bytearray()
            cur_header_value = bytearray()
            total_files = 0
            total_bytes = 0
            original_total_bytes = 0
            stream_error: Exception | None = None

            def flush_header() -> None:
                if cur_header_field:
                    current_headers[bytes(cur_header_field).lower()] = bytes(cur_header_value)
                    cur_header_field.clear()
                    cur_header_value.clear()

            def on_part_begin() -> None:
                nonlocal current_part, current_headers
                current_part = _ActivePartState()
                current_headers = {}
                cur_header_field.clear()
                cur_header_value.clear()

            def on_header_field(data: bytes, start: int, end: int) -> None:
                cur_header_field.extend(data[start:end])

            def on_header_value(data: bytes, start: int, end: int) -> None:
                cur_header_value.extend(data[start:end])

            def on_header_end() -> None:
                flush_header()

            def on_headers_finished() -> None:
                nonlocal total_files
                flush_header()
                assert current_part is not None
                disp_raw = current_headers.get(b"content-disposition", b"")
                _, disp_params = parse_options_header(disp_raw)
                field_name = disp_params.get(b"name", b"").decode("utf-8", errors="replace")
                current_part.field_name = field_name

                ctype_part = current_headers.get(b"content-type", b"").decode("latin-1", errors="replace")
                mime = ctype_part.split(";")[0].strip().lower()
                raw_fn = _extract_disposition_filename(disp_params, disp_raw)
                has_filename_param = (
                    (b"filename" in disp_params)
                    or (b"filename*" in disp_params)
                    or bool(raw_fn)
                )
                looks_like_file_field = field_name.strip().lower() in _FILE_FIELD_NAMES
                looks_like_binary_part = mime.startswith(_BINARY_MIME_PREFIXES) or mime in _BINARY_MIME_EXACT

                if has_filename_param or looks_like_file_field or looks_like_binary_part:
                    probe_name = sanitize_filename(raw_fn)
                    raw_ext = Path(probe_name).suffix.lower()
                    if raw_ext in BLOCKED_EXTENSIONS:
                        raise FileValidationError(
                            "BLOCKED_FILE_TYPE",
                            f"File type '{raw_ext}' is blocked for security reasons.",
                            status_code=415,
                        )
                    sanitized, category, ext = resolve_upload_file_meta(raw_fn, mime, b"")
                    needs_sniff = (not raw_ext) and (mime not in MIME_TO_EXTENSION)

                    current_part.is_file = True
                    current_part.file_id = str(uuid.uuid4())
                    current_part.original_filename = raw_fn or sanitized
                    current_part.sanitized_filename = sanitized
                    current_part.category = category
                    current_part.extension = ext
                    current_part.mime_type = mime or "application/octet-stream"
                    current_part.needs_header_classification = needs_sniff
                    total_files += 1
                    self._open_part_file(
                        current_part,
                        transfer_id=transfer_id,
                        device_id=device["id"],
                        quality_mode=resolved_quality,
                    )

            def on_part_data(data: bytes, start: int, end: int) -> None:
                if current_part is None:
                    return
                chunk = data[start:end]
                if current_part.is_file:
                    self._write_part_chunk(
                        current_part,
                        chunk,
                        device_name=device["name"],
                        total_hint=content_length_hint,
                    )
                else:
                    if sum(len(c) for c in current_part.text_chunks) < 8192:
                        current_part.text_chunks.append(chunk)

            def on_part_end() -> None:
                nonlocal current_part, resolved_quality
                if current_part is None:
                    return
                if current_part.is_file:
                    self._close_staged_part(current_part)
                    staged_parts.append(current_part)
                else:
                    val = b"".join(current_part.text_chunks).decode("utf-8", errors="replace").strip()
                    if current_part.field_name == "source" and val:
                        with self.repo.db.transaction() as conn:
                            conn.execute(
                                "UPDATE transfers SET source = ? WHERE id = ?;",
                                (val[:32], transfer_id),
                            )
                    elif current_part.field_name == "quality_mode" and val:
                        if not request.query_params.get("quality_mode") and not request.headers.get(
                            "x-quality-mode"
                        ):
                            resolved_quality = _normalize_quality_mode(val, resolved_quality)
                            with self.repo.db.transaction() as conn:
                                conn.execute(
                                    "UPDATE transfers SET quality_mode = ? WHERE id = ?;",
                                    (resolved_quality, transfer_id),
                                )
                current_part = None

            parser = MultipartParser(
                boundary=boundary,
                callbacks={
                    "on_part_begin": on_part_begin,
                    "on_header_field": on_header_field,
                    "on_header_value": on_header_value,
                    "on_header_end": on_header_end,
                    "on_headers_finished": on_headers_finished,
                    "on_part_data": on_part_data,
                    "on_part_end": on_part_end,
                },
            )

            try:
                async for chunk in request.stream():
                    if chunk:
                        parser.write(chunk)
                parser.finalize()
                if current_part is not None:
                    self._abort_part(
                        current_part,
                        "cancelled",
                        "Upload stream ended before closing multipart boundary.",
                    )
                    current_part = None
                    raise TransferError(
                        "INCOMPLETE_UPLOAD",
                        "Upload stream ended before file transfer completed.",
                        status_code=400,
                    )
            except ClientDisconnect as exc:
                stream_error = exc
                self._abort_part(current_part, "cancelled", "Client disconnected mid-upload.")
                for sp in staged_parts:
                    self._abort_part(sp, "cancelled", "Client disconnected mid-upload.")
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=total_files,
                    completed_files=0,
                    total_bytes=0,
                    status="cancelled",
                    error_message="Client disconnected mid-upload.",
                )
                raise TransferError(
                    "CLIENT_DISCONNECTED",
                    "Upload connection was interrupted before completion.",
                    status_code=499,
                ) from exc
            except (FileValidationError, TransferError, DiskFullError) as exc:
                stream_error = exc
                msg = getattr(exc, "message", str(exc))
                self._abort_part(current_part, "failed", msg)
                for sp in staged_parts:
                    self._abort_part(sp, "failed", msg)
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=total_files,
                    completed_files=0,
                    total_bytes=0,
                    status="failed",
                    error_message=msg,
                )
                if isinstance(exc, DiskFullError):
                    raise TransferError("DISK_FULL", str(exc), status_code=507) from exc
                if isinstance(exc, FileValidationError):
                    raise TransferError(exc.code, exc.message, status_code=exc.status_code) from exc
                raise
            except MultipartParseError as exc:
                stream_error = exc
                self._abort_part(current_part, "failed", "Malformed multipart stream.")
                for sp in staged_parts:
                    self._abort_part(sp, "failed", "Malformed multipart stream.")
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=total_files,
                    completed_files=0,
                    total_bytes=0,
                    status="failed",
                    error_message="Malformed multipart upload payload.",
                )
                raise TransferError(
                    "MALFORMED_UPLOAD",
                    "Upload stream could not be parsed as multipart/form-data.",
                    status_code=400,
                ) from exc
            except Exception as exc:
                stream_error = exc
                logger.exception("Unexpected error during multipart upload: %s", exc)
                self._abort_part(current_part, "failed", "Internal write failure.")
                for sp in staged_parts:
                    self._abort_part(sp, "failed", "Internal write failure.")
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=total_files,
                    completed_files=0,
                    total_bytes=0,
                    status="failed",
                    error_message=str(exc),
                )
                raise TransferError(
                    "UPLOAD_ERROR",
                    "Failed to save uploaded file on Windows.",
                    status_code=500,
                ) from exc
            finally:
                if current_part is not None:
                    self._abort_part(
                        current_part,
                        "failed",
                        str(stream_error) if stream_error else "Upload did not complete cleanly.",
                    )
                    current_part = None

            if not staged_parts:
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=0,
                    completed_files=0,
                    total_bytes=0,
                    status="failed",
                    error_message="No files found in multipart payload.",
                )
                raise TransferError(
                    "NO_FILES",
                    "No file fields were included in the upload request.",
                    status_code=400,
                )

            try:
                for sp in staged_parts:
                    record = await self._finalize_and_commit_part(sp, device=device, quality_mode=resolved_quality)
                    completed_records.append(record)
                    total_bytes += int(record["size_bytes"])
                    original_total_bytes += int(record["original_size_bytes"])
            except Exception as exc:
                for sp in staged_parts:
                    if sp.temp_path is not None:
                        self._abort_part(sp, "failed", str(exc))
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=len(staged_parts),
                    completed_files=len(completed_records),
                    total_bytes=total_bytes,
                    original_total_bytes=original_total_bytes,
                    status="partial" if completed_records else "failed",
                    error_message=str(exc),
                )
                raise TransferError("UPLOAD_ERROR", f"Failed committing file: {exc}", status_code=500) from exc

            self.repo.finalize_transfer(
                transfer_id,
                total_files=len(completed_records),
                completed_files=len(completed_records),
                total_bytes=total_bytes,
                original_total_bytes=original_total_bytes,
                status="completed",
            )
            return {
                "status": "completed",
                "transfer_id": transfer_id,
                "direction": "iphone_to_pc",
                "quality_mode": resolved_quality,
                "completed_files": len(completed_records),
                "original_total_bytes": original_total_bytes,
                "total_bytes": total_bytes,
                "files": [
                    {
                        "id": r["id"],
                        "original_filename": r["original_filename"],
                        "stored_filename": r["stored_filename"],
                        "category": r["category"],
                        "original_size_bytes": r["original_size_bytes"],
                        "size_bytes": r["size_bytes"],
                        "quality_mode": r["quality_mode"],
                        "compression_ratio": r["compression_ratio"],
                        "sha256": r["sha256"],
                    }
                    for r in completed_records
                ],
            }

    async def handle_raw_upload(
        self,
        request: Request,
        device: dict[str, Any],
        client_ip: str,
        require_filename_header: bool = False,
    ) -> dict[str, Any]:
        """Stream raw HTTP request body directly to disk (ideal for Shortcuts Request Body: File)."""
        raw_filename_hdr = request.headers.get("x-filename", "").strip()
        if not raw_filename_hdr:
            disp_hdr = request.headers.get("content-disposition", "")
            if disp_hdr:
                disp_raw = disp_hdr.encode("latin-1", errors="replace")
                _, disp_params = parse_options_header(disp_raw)
                raw_filename_hdr = _extract_disposition_filename(disp_params, disp_raw).strip()
        if not raw_filename_hdr:
            raw_filename_hdr = request.query_params.get("filename", "").strip()

        if require_filename_header and not raw_filename_hdr:
            raise TransferError(
                "MISSING_FILENAME",
                "Header 'X-Filename' is required for /api/v1/upload/raw.",
                status_code=400,
            )

        decoded_name = urllib.parse.unquote(raw_filename_hdr) if raw_filename_hdr else ""
        mime = request.headers.get("content-type", "application/octet-stream").split(";")[0].strip().lower()
        probe_name = sanitize_filename(decoded_name) if decoded_name else ""
        raw_ext = Path(probe_name).suffix.lower() if probe_name else ""
        if raw_ext in BLOCKED_EXTENSIONS:
            raise TransferError(
                "BLOCKED_FILE_TYPE",
                f"File type '{raw_ext}' is blocked for security reasons.",
                status_code=415,
            )

        sanitized, category, ext = resolve_upload_file_meta(decoded_name, mime, b"")
        needs_sniff = (not raw_ext) and (mime not in MIME_TO_EXTENSION)

        source_hdr = request.headers.get("x-source", "shortcut").strip()[:32] or "shortcut"
        resolved_quality = self._resolve_request_quality_mode(request)
        content_length_hdr = request.headers.get("content-length")
        total_hint = int(content_length_hdr) if (content_length_hdr and content_length_hdr.isdigit()) else None

        async with self._semaphore:
            transfer = self.repo.create_transfer(
                device_id=device["id"],
                source=source_hdr,
                client_ip=client_ip,
                direction="iphone_to_pc",
                source_device=device["name"],
                destination_device=self.config.server_name,
                quality_mode=resolved_quality,
            )
            transfer_id = transfer["id"]
            part = _ActivePartState(
                is_file=True,
                field_name="raw",
                file_id=str(uuid.uuid4()),
                original_filename=decoded_name or sanitized,
                sanitized_filename=sanitized,
                category=category,
                extension=ext,
                mime_type=mime or "application/octet-stream",
                needs_header_classification=needs_sniff,
            )

            try:
                self._open_part_file(
                    part,
                    transfer_id=transfer_id,
                    device_id=device["id"],
                    quality_mode=resolved_quality,
                )
                async for chunk in request.stream():
                    if chunk:
                        self._write_part_chunk(
                            part,
                            chunk,
                            device_name=device["name"],
                            total_hint=total_hint,
                        )

                if part.bytes_written == 0:
                    raise TransferError(
                        "EMPTY_FILE",
                        "Uploaded file body was empty (0 bytes).",
                        status_code=400,
                    )

                self._close_staged_part(part)
                record = await self._finalize_and_commit_part(
                    part, device=device, quality_mode=resolved_quality
                )
                self.repo.finalize_transfer(
                    transfer_id,
                    total_files=1,
                    completed_files=1,
                    total_bytes=record["size_bytes"],
                    original_total_bytes=record["original_size_bytes"],
                    status="completed",
                )
                return {
                    "status": "completed",
                    "transfer_id": transfer_id,
                    "direction": "iphone_to_pc",
                    "quality_mode": resolved_quality,
                    "completed_files": 1,
                    "original_total_bytes": record["original_size_bytes"],
                    "total_bytes": record["size_bytes"],
                    "files": [
                        {
                            "id": record["id"],
                            "original_filename": record["original_filename"],
                            "stored_filename": record["stored_filename"],
                            "category": record["category"],
                            "original_size_bytes": record["original_size_bytes"],
                            "size_bytes": record["size_bytes"],
                            "quality_mode": record["quality_mode"],
                            "compression_ratio": record["compression_ratio"],
                            "sha256": record["sha256"],
                        }
                    ],
                }
            except ClientDisconnect as exc:
                self._abort_part(part, "cancelled", "Client disconnected mid-upload.")
                self.repo.finalize_transfer(
                    transfer_id, 1, 0, 0, "cancelled", "Client disconnected mid-upload."
                )
                raise TransferError(
                    "CLIENT_DISCONNECTED",
                    "Upload connection was interrupted before completion.",
                    status_code=499,
                ) from exc
            except (FileValidationError, TransferError, DiskFullError) as exc:
                msg = getattr(exc, "message", str(exc))
                self._abort_part(part, "failed", msg)
                self.repo.finalize_transfer(transfer_id, 1, 0, 0, "failed", msg)
                if isinstance(exc, DiskFullError):
                    raise TransferError("DISK_FULL", str(exc), status_code=507) from exc
                if isinstance(exc, FileValidationError):
                    raise TransferError(exc.code, exc.message, status_code=exc.status_code) from exc
                raise
            except Exception as exc:
                logger.exception("Unexpected error during raw upload: %s", exc)
                self._abort_part(part, "failed", "Internal write failure.")
                self.repo.finalize_transfer(transfer_id, 1, 0, 0, "failed", str(exc))
                raise TransferError(
                    "UPLOAD_ERROR",
                    "Failed to save uploaded file on Windows.",
                    status_code=500,
                ) from exc
