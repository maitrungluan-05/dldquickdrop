"""File upload, transfer history, thumbnail, folder reveal, and deletion routes."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import (
    AppContainer,
    get_client_ip,
    get_container,
    require_device_auth,
    require_localhost_admin,
)
from app.security.rate_limit import RateLimitExceeded
from app.security.validator import SecurityError
from app.services.transfer_service import TransferError

logger = logging.getLogger("quickdrop.api.transfer")

router = APIRouter(prefix="/api/v1", tags=["transfer"])


@router.post("/upload")
async def upload_multipart(
    request: Request,
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    """Streaming upload supporting multipart/form-data (1 or many files) and raw file fallback."""
    client_ip = get_client_ip(request)
    try:
        container.rate_limiter.check("upload", client_ip, max_requests=1000, window_seconds=60)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMITED",
                "message": "Too many upload requests in a short window. Wait briefly and retry.",
                "retry_after": exc.retry_after,
            },
        ) from exc

    content_type = request.headers.get("content-type", "").lower()
    try:
        if "multipart/form-data" in content_type:
            return await container.transfer_service.handle_multipart_upload(
                request=request,
                device=device,
                client_ip=client_ip,
            )
        return await container.transfer_service.handle_raw_upload(
            request=request,
            device=device,
            client_ip=client_ip,
            require_filename_header=False,
        )
    except TransferError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.post("/upload/raw")
async def upload_raw_stream(
    request: Request,
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    """Streaming raw binary upload (ideal for iOS Shortcuts Request Body: File on large videos)."""
    client_ip = get_client_ip(request)
    try:
        container.rate_limiter.check("upload", client_ip, max_requests=1000, window_seconds=60)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMITED",
                "message": "Too many upload requests in a short window. Wait briefly and retry.",
                "retry_after": exc.retry_after,
            },
        ) from exc

    try:
        return await container.transfer_service.handle_raw_upload(
            request=request,
            device=device,
            client_ip=client_ip,
            require_filename_header=False,
        )
    except TransferError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/transfers")
def list_transfers(
    q: str = Query(default="", max_length=128),
    category: str = Query(default="all"),
    status: str = Query(default="all"),
    device_id: str = Query(default=""),
    direction: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    items, total = container.repo.query_files(
        q=q,
        category=category,
        status=status,
        device_id=device_id,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/files/{file_id}/thumbnail")
def get_file_thumbnail(
    file_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> FileResponse:
    record = container.repo.get_file_by_id(file_id)
    if not record or record["status"] != "completed":
        raise HTTPException(
            status_code=404,
            detail={"code": "FILE_NOT_FOUND", "message": "File record not found."},
        )
    if record["category"] != "photos":
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_THUMBNAIL", "message": "Thumbnails are only generated for images."},
        )
    thumb = container.file_manager.get_or_create_thumbnail(
        file_id=file_id,
        storage_path=record["storage_path"],
    )
    if thumb is None or not thumb.is_file():
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_THUMBNAIL", "message": "Thumbnail unavailable for this file."},
        )
    return FileResponse(path=str(thumb), media_type="image/jpeg")


@router.post("/files/{file_id}/open-folder")
def open_file_folder(
    file_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    record = container.repo.get_file_by_id(file_id)
    if not record:
        raise HTTPException(
            status_code=404,
            detail={"code": "FILE_NOT_FOUND", "message": "File record not found."},
        )
    file_path = Path(record["storage_path"])
    if sys.platform == "win32":
        if file_path.is_file():
            subprocess.Popen(["explorer", f"/select,{file_path}"])
        elif file_path.parent.is_dir():
            subprocess.Popen(["explorer", str(file_path.parent)])
        else:
            subprocess.Popen(["explorer", str(container.file_manager.save_dir)])
    return {"opened": True, "path": str(file_path.parent)}


@router.delete("/files/{file_id}")
def delete_file(
    file_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    record = container.repo.get_file_by_id(file_id)
    if not record or record["status"] == "deleted":
        raise HTTPException(
            status_code=404,
            detail={"code": "FILE_NOT_FOUND", "message": "File record not found."},
        )
    try:
        removed_from_disk = container.file_manager.delete_received_file(
            record["storage_path"], file_id=file_id
        )
    except SecurityError as exc:
        raise HTTPException(
            status_code=403,
            detail={"code": "SECURITY_VIOLATION", "message": str(exc)},
        ) from exc

    container.repo.mark_file_deleted(file_id)
    container.events.publish("file_deleted", {"file_id": file_id})
    return {"deleted": True, "removed_from_disk": removed_from_disk, "file_id": file_id}
