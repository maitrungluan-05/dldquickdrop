"""Paired devices and token verification routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import AppContainer, get_container, require_device_auth, require_localhost_admin
from app.services.push_notifier import extract_ntfy_topic_name

router = APIRouter(prefix="/api/v1", tags=["devices"])


@router.get("/auth/verify")
def verify_device_token(
    device: dict = Depends(require_device_auth),
    container: AppContainer = Depends(get_container),
) -> dict:
    """Confirm device token validity for Web App & Shortcuts health checks."""
    base_url = container.pairing_service.get_base_url()
    fallback_base = container.pairing_service.get_fallback_ip_url()
    return {
        "valid": True,
        "device_id": device["id"],
        "device_name": device["name"],
        "device_type": device["device_type"],
        "server_name": container.config.server_name,
        "max_file_size_mb": container.config.max_file_size_mb,
        "default_quality_mode": container.config.default_quality_mode,
        "base_url": base_url,
        "fallback_base_url": fallback_base,
        "mdns_active": container.mdns.is_active,
        "mdns_hostname": container.mdns.active_hostname,
        "upload_url": f"{base_url}/api/v1/upload",
        "fallback_upload_url": f"{fallback_base}/api/v1/upload",
        "pull_url": f"{base_url}/api/v1/outbound/shortcut/pull",
        "fallback_pull_url": f"{fallback_base}/api/v1/outbound/shortcut/pull",
        "raw_upload_url": f"{base_url}/api/v1/upload/raw",
        "push_notify_enabled": container.config.push_notify_enabled,
        "push_topic_url": container.config.push_topic_url if container.config.push_notify_enabled else "",
        "push_topic_name": (
            extract_ntfy_topic_name(container.config.push_topic_url)
            if container.config.push_notify_enabled
            else ""
        ),
    }


@router.get("/devices")
def list_devices(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    return {"devices": container.repo.list_devices()}


@router.post("/devices/{device_id}/disconnect")
def disconnect_device(
    device_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    device = container.pairing_service.disconnect_device(device_id, connected=False)
    if not device:
        raise HTTPException(
            status_code=404,
            detail={"code": "DEVICE_NOT_FOUND", "message": "Device not found."},
        )
    return {"device": device}


@router.post("/devices/{device_id}/reconnect")
def reconnect_device(
    device_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    device = container.pairing_service.disconnect_device(device_id, connected=True)
    if not device:
        raise HTTPException(
            status_code=404,
            detail={"code": "DEVICE_NOT_FOUND", "message": "Device not found."},
        )
    if int(device["is_revoked"]) == 1:
        raise HTTPException(
            status_code=409,
            detail={"code": "DEVICE_REVOKED", "message": "Revoked devices must be re-paired."},
        )
    return {"device": device}


@router.post("/devices/{device_id}/revoke")
def revoke_device(
    device_id: str,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    device = container.pairing_service.revoke_device(device_id)
    if not device:
        raise HTTPException(
            status_code=404,
            detail={"code": "DEVICE_NOT_FOUND", "message": "Device not found."},
        )
    return {"device": device}


@router.post("/devices/deduplicate")
def deduplicate_devices(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    result = container.pairing_service.deduplicate_devices()
    return {**result, "devices": container.repo.list_devices()}


@router.post("/devices/clear-all")
def clear_all_devices(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    result = container.pairing_service.clear_all_devices()
    return {**result, "devices": container.repo.list_devices()}
