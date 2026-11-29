"""Device pairing and QR routes."""

from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import (
    AppContainer,
    _extract_bearer_token,
    get_client_ip,
    get_container,
    require_localhost_admin,
)
from app.security.rate_limit import RateLimitExceeded
from app.security.tokens import hash_token
from app.services.pairing_service import PairingError

router = APIRouter(prefix="/api/v1/pairing", tags=["pairing"])
pair_router = APIRouter(prefix="/api/v1/pair", tags=["pairing"])


class CreatePairingRequest(BaseModel):
    ttl_seconds: int | None = Field(default=None, ge=30, le=1800)


class ClaimPairingRequest(BaseModel):
    code: str = Field(..., min_length=8, max_length=256)
    device_name: str = Field(default="iPhone", max_length=64)
    device_type: str = Field(default="iOS", max_length=32)
    client_id: str = Field(default="", max_length=128)


@router.post("/sessions")
def create_pairing_session(
    body: CreatePairingRequest | None = None,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    ttl = body.ttl_seconds if body else None
    return container.pairing_service.create_session(ttl_seconds=ttl)


@router.get("/sessions/active")
def get_active_pairing_session(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    active = container.pairing_service.get_active_session_info()
    return {"active": active}


@router.post("/sessions/revoke")
def revoke_active_pairing_sessions(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    revoked = container.pairing_service.revoke_all_sessions()
    return {"revoked_count": revoked}


@router.get("/qr.png")
def get_pairing_qr_png(
    container: AppContainer = Depends(require_localhost_admin),
) -> Response:
    png_bytes = container.pairing_service.render_qr_png()
    return Response(content=png_bytes, media_type="image/png")


@router.post("/claim")
def claim_pairing_session(
    body: ClaimPairingRequest,
    request: Request,
    container: AppContainer = Depends(get_container),
) -> dict:
    client_ip = get_client_ip(request)
    try:
        container.rate_limiter.check("pairing_claim", client_ip, max_requests=10, window_seconds=60)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMITED",
                "message": "Too many pairing attempts. Wait a minute and scan a fresh QR code.",
                "retry_after": exc.retry_after,
            },
        ) from exc

    user_agent = request.headers.get("user-agent", "")
    try:
        return container.pairing_service.claim_session(
            code=body.code,
            device_name=body.device_name,
            device_type=body.device_type,
            user_agent=user_agent,
            client_ip=client_ip,
            client_id=body.client_id,
        )
    except PairingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


def _clean_url(url: str) -> str:
    """Strip any stray whitespace/newlines and trailing slashes from generated URLs."""
    return re.sub(r"\s+", "", (url or "").strip()).rstrip("/")


def _resolve_authenticated_pair_device(
    request: Request,
    token: str | None,
    container: AppContainer,
) -> tuple[str, dict]:
    """Authenticate a device via ?token= query param or Authorization Bearer header."""
    raw_token = (token or "").strip()
    if raw_token.lower().startswith("bearer "):
        raw_token = raw_token[7:].strip()
    if not raw_token:
        raw_token = (_extract_bearer_token(request) or "").strip()

    if not raw_token:
        raise HTTPException(
            status_code=401,
            detail={"code": "AUTH_MISSING", "message": "Missing device token."},
        )

    device = container.repo.get_device_by_token_hash(hash_token(raw_token))
    if device is None:
        raise HTTPException(
            status_code=401,
            detail={"code": "AUTH_INVALID", "message": "Invalid device token."},
        )
    if int(device["is_revoked"]) == 1:
        raise HTTPException(
            status_code=401,
            detail={"code": "DEVICE_REVOKED", "message": "This device token has been revoked."},
        )
    if int(device["is_connected"]) == 0:
        raise HTTPException(
            status_code=403,
            detail={"code": "DEVICE_DISCONNECTED", "message": "This device is currently disconnected."},
        )

    container.repo.touch_device_seen(device["id"], get_client_ip(request))
    return raw_token, device


@pair_router.get("/config.json")
def download_pair_config_json(
    request: Request,
    token: str | None = Query(default=None),
    use_ip: bool = Query(default=True),
    container: AppContainer = Depends(get_container),
) -> Response:
    """Download compact config.json as text/plain defaulting to direct Windows LAN IPv4."""
    raw_token, _device = _resolve_authenticated_pair_device(request, token, container)
    ip_url = _clean_url(container.pairing_service.get_fallback_ip_url())
    mdns_url = _clean_url(container.pairing_service.get_base_url())
    if use_ip and "://127." not in ip_url:
        primary_url = ip_url
    else:
        primary_url = mdns_url

    payload = json.dumps(
        {
            "token": f"Bearer {raw_token}",
            "url": primary_url,
            "ip_url": ip_url,
            "mdns_url": mdns_url,
            "upload_url": f"{primary_url}/api/v1/upload",
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    return Response(
        content=payload,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="config.json"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@pair_router.get("/lan-url")
def get_pair_lan_url(
    request: Request,
    token: str | None = Query(default=None),
    container: AppContainer = Depends(get_container),
) -> Response:
    """Return the clean direct Windows LAN IPv4 base URL (http://<LAN_IP>:<port>) as plain text."""
    _resolve_authenticated_pair_device(request, token, container)
    ip_url = _clean_url(container.pairing_service.get_fallback_ip_url())
    return Response(
        content=ip_url.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
