"""Device pairing and QR routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import AppContainer, get_client_ip, get_container, require_localhost_admin
from app.security.rate_limit import RateLimitExceeded
from app.services.pairing_service import PairingError

router = APIRouter(prefix="/api/v1/pairing", tags=["pairing"])


class CreatePairingRequest(BaseModel):
    ttl_seconds: int | None = Field(default=None, ge=60, le=1800)


class ClaimPairingRequest(BaseModel):
    code: str = Field(..., min_length=8, max_length=256)
    device_name: str = Field(default="iPhone", max_length=64)
    device_type: str = Field(default="iOS", max_length=32)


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
        )
    except PairingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
