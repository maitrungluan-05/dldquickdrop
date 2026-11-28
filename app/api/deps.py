"""Shared FastAPI dependencies: device authentication, localhost admin guard, and rate limits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Depends, HTTPException, Request

from app.core.config import AppConfig
from app.core.events import EventBus
from app.core.mdns import MDNSBroadcaster
from app.database.repositories import QuickDropRepository
from app.security.rate_limit import RateLimiter, RateLimitExceeded
from app.security.tokens import constant_time_equals, hash_token
from app.services.outbound_service import OutboundService
from app.services.pairing_service import PairingService
from app.services.transfer_service import TransferService
from app.storage.file_manager import FileManager


@dataclass
class AppContainer:
    """Dependency container attached to FastAPI app.state."""

    config: AppConfig
    repo: QuickDropRepository
    events: EventBus
    file_manager: FileManager
    pairing_service: PairingService
    transfer_service: TransferService
    outbound_service: OutboundService
    rate_limiter: RateLimiter
    mdns: MDNSBroadcaster
    runtime_callbacks: Any = None


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _extract_bearer_token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        if token:
            return token
    alt = request.headers.get("x-quickdrop-token", "").strip()
    return alt or None


def require_localhost_admin(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> AppContainer:
    """Allow local desktop UI / local test suite only with valid per-process admin key."""
    host = get_client_ip(request)
    if host not in {"127.0.0.1", "::1", "testclient"}:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "ADMIN_FORBIDDEN",
                "message": "Admin endpoints are restricted to localhost.",
            },
        )
    provided_key = request.headers.get("x-local-admin-key") or request.query_params.get("admin_key")
    if not provided_key or not constant_time_equals(provided_key, container.config.local_admin_key):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "ADMIN_UNAUTHORIZED",
                "message": "Missing or invalid local admin key.",
            },
        )
    return container


def require_device_auth(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Authenticate an iPhone/Web client via hashed device token."""
    client_ip = get_client_ip(request)
    raw_token = _extract_bearer_token(request)
    if not raw_token:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTH_MISSING",
                "message": "Authentication token required. Pair this device via QR code first.",
            },
        )

    token_hash = hash_token(raw_token)
    device = container.repo.get_device_by_token_hash(token_hash)
    if device is None:
        try:
            container.rate_limiter.check("auth_failure", client_ip, max_requests=20, window_seconds=60)
        except RateLimitExceeded as exc:
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "RATE_LIMITED",
                    "message": "Too many failed authentication attempts. Wait a minute and try again.",
                    "retry_after": exc.retry_after,
                },
            ) from exc
        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTH_INVALID",
                "message": "Device token is invalid. Scan a new pairing QR code.",
            },
        )

    if int(device["is_revoked"]) == 1:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "DEVICE_REVOKED",
                "message": "This device has been revoked on Windows. Scan a new pairing QR code.",
            },
        )

    if int(device["is_connected"]) == 0:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "DEVICE_DISCONNECTED",
                "message": "This device is currently disconnected on Windows. Reconnect it in Devices.",
            },
        )

    container.repo.touch_device_seen(device["id"], client_ip)
    return device
