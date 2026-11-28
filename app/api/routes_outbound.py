"""Routes for Windows PC -> iPhone outbound transfers, approvals, previews, and authenticated downloads."""

from __future__ import annotations

import urllib.parse
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import (
    AppContainer,
    _extract_bearer_token,
    get_client_ip,
    get_container,
    require_device_auth,
    require_localhost_admin,
)
from app.security.tokens import hash_token
from app.services.outbound_service import OutboundError

router = APIRouter(prefix="/api/v1/outbound", tags=["outbound"])


class CreateOutboundRequest(BaseModel):
    device_id: str = Field(..., min_length=1)
    file_paths: list[str] = Field(..., min_length=1, max_length=200)
    quality_mode: Literal["original", "optimized"] | None = None


def _optional_device_auth(request: Request, container: AppContainer) -> dict | None:
    raw_token = _extract_bearer_token(request)
    if not raw_token:
        return None
    device = container.repo.get_device_by_token_hash(hash_token(raw_token))
    if device is None or int(device["is_revoked"]) == 1 or int(device["is_connected"]) == 0:
        return None
    container.repo.touch_device_seen(device["id"], get_client_ip(request))
    return device


@router.post("/transfers")
def create_outbound_transfer(
    body: CreateOutboundRequest,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    try:
        transfer = container.outbound_service.create_outbound_transfer(
            device_id=body.device_id,
            file_paths=body.file_paths,
            quality_mode=body.quality_mode,
        )
        return {"transfer": transfer}
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/transfers/all")
def list_all_outbound_transfers(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    return {"transfers": container.outbound_service.list_all()}


@router.post("/transfers/{transfer_id}/cancel")
def cancel_outbound_transfer(
    transfer_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    try:
        transfer = container.outbound_service.cancel_transfer(transfer_id)
        return {"transfer": transfer}
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/transfers")
def list_device_outbound_transfers(
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    return {"transfers": container.outbound_service.list_for_device(device["id"])}


@router.post("/shortcut/pull")
def shortcut_pull_pending(
    request: Request,
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    """One-tap Apple Shortcut endpoint: approves pending transfers and returns flat download URLs."""
    req_host = (request.url.hostname or "").lower()
    if req_host and req_host != "testserver":
        base_url = str(request.base_url).rstrip("/")
    else:
        base_url = container.pairing_service.get_base_url()
    try:
        return container.outbound_service.pull_pending_for_shortcut(device, base_url=base_url)
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.post("/transfers/{transfer_id}/accept")
def accept_outbound_transfer(
    transfer_id: str,
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    try:
        return container.outbound_service.accept_transfer(transfer_id, device)
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.post("/transfers/{transfer_id}/decline")
def decline_outbound_transfer(
    transfer_id: str,
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    try:
        transfer = container.outbound_service.decline_transfer(transfer_id, device)
        return {"transfer": transfer}
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/files/{file_id}/preview")
def preview_outbound_file(
    file_id: str,
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> FileResponse:
    try:
        thumb = container.outbound_service.resolve_authorized_preview(file_id, device)
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    if thumb is None or not thumb.is_file():
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_PREVIEW", "message": "Preview unavailable for this file."},
        )
    return FileResponse(path=str(thumb), media_type="image/jpeg")


@router.get("/files/{file_id}/download")
def download_outbound_file(
    file_id: str,
    request: Request,
    dl_token: str | None = Query(default=None),
    container: AppContainer = Depends(get_container),
) -> StreamingResponse:
    device = _optional_device_auth(request, container)
    try:
        transfer, file_rec, file_path = container.outbound_service.resolve_authorized_download(
            file_id=file_id,
            device=device,
            dl_token=dl_token,
        )
    except OutboundError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    filename = file_rec["stored_filename"]
    encoded_name = urllib.parse.quote(filename)
    suffix = Path(filename).suffix.encode("ascii", "ignore").decode("ascii")
    ascii_stem = Path(filename).stem.encode("ascii", "ignore").decode("ascii").replace('"', "").strip()
    ascii_name = f"{ascii_stem or 'download'}{suffix}".replace('"', "")
    headers = {
        "Content-Disposition": f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{encoded_name}',
        "Content-Length": str(file_rec["size_bytes"] or file_path.stat().st_size),
        "Cache-Control": "no-store",
    }
    return StreamingResponse(
        container.outbound_service.stream_file_chunks(transfer, file_rec, file_path),
        media_type=file_rec["mime_type"] or "application/octet-stream",
        headers=headers,
    )
