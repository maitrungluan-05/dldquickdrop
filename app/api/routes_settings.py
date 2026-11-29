"""Settings and storage management routes."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import AppContainer, require_localhost_admin
from app.core.network import resolve_advertised_ip
from app.core.system_integration import (
    check_windows_firewall_rule,
    configure_windows_firewall,
    is_windows_autostart_enabled,
    set_windows_autostart,
)
from app.services.push_notifier import (
    extract_ntfy_topic_name,
    generate_random_ntfy_topic_url,
    send_push_notification,
    validate_push_topic_url,
)

router = APIRouter(prefix="/api/v1", tags=["settings"])


class SettingsUpdate(BaseModel):
    save_directory: str | None = None
    photos_directory: str | None = None
    port: int | None = Field(default=None, ge=1024, le=65535)
    max_file_size_mb: int | None = Field(default=None, ge=0, le=102400)
    max_concurrent_uploads: int | None = Field(default=None, ge=1, le=16)
    pairing_ttl_seconds: int | None = Field(default=None, ge=30, le=1800)
    max_paired_devices: int | None = Field(default=None, ge=1, le=20)
    require_pairing_approval: bool | None = None
    idle_timeout_minutes: int | None = Field(default=None, ge=0, le=1440)
    cafe_mode: bool | None = None
    auto_start: bool | None = None
    start_minimized: bool | None = None
    notifications_enabled: bool | None = None
    push_notify_enabled: bool | None = None
    push_topic_url: str | None = Field(default=None, max_length=512)
    preferred_interface: str | None = Field(default=None, max_length=64)
    server_name: str | None = Field(default=None, min_length=1, max_length=64)
    mdns_enabled: bool | None = None
    mdns_hostname: str | None = Field(default=None, min_length=1, max_length=48)
    default_quality_mode: str | None = Field(default=None)
    compression_max_edge: int | None = Field(default=None, ge=1280, le=4096)
    compression_jpeg_quality: int | None = Field(default=None, ge=60, le=95)
    language: Literal["vi", "en"] | None = None


class AutoStartRequest(BaseModel):
    enabled: bool
    start_minimized: bool = True


class FirewallRequest(BaseModel):
    allow_uac_prompt: bool = False


class PushTestRequest(BaseModel):
    push_topic_url: str | None = Field(default=None, max_length=512)


@router.get("/settings")
def get_settings(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    return {
        "settings": container.config.to_settings_dict(),
        "storage": container.file_manager.get_storage_summary(),
    }


@router.put("/settings")
def update_settings(
    body: SettingsUpdate,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    old_port = container.config.port
    updates: dict[str, str] = {}

    if body.save_directory is not None:
        candidate = Path(body.save_directory).expanduser().resolve()
        try:
            candidate.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "INVALID_DIRECTORY",
                    "message": f"Cannot access or create save directory: {exc}",
                },
            ) from exc
        updates["save_directory"] = str(candidate)

    if body.photos_directory is not None:
        raw_pdir = body.photos_directory.strip()
        if raw_pdir:
            p_candidate = Path(raw_pdir).expanduser().resolve()
            try:
                p_candidate.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "code": "INVALID_DIRECTORY",
                        "message": f"Cannot access or create photos directory: {exc}",
                    },
                ) from exc
            updates["photos_directory"] = str(p_candidate)
        else:
            updates["photos_directory"] = ""

    if body.port is not None:
        updates["port"] = str(body.port)
    if body.max_file_size_mb is not None:
        updates["max_file_size_mb"] = str(body.max_file_size_mb)
    if body.max_concurrent_uploads is not None:
        updates["max_concurrent_uploads"] = str(body.max_concurrent_uploads)
    if body.pairing_ttl_seconds is not None:
        updates["pairing_ttl_seconds"] = str(body.pairing_ttl_seconds)
    if body.max_paired_devices is not None:
        updates["max_paired_devices"] = str(body.max_paired_devices)
    if body.require_pairing_approval is not None:
        updates["require_pairing_approval"] = "true" if body.require_pairing_approval else "false"
    if body.idle_timeout_minutes is not None:
        updates["idle_timeout_minutes"] = str(body.idle_timeout_minutes)
    if body.cafe_mode is not None:
        updates["cafe_mode"] = "true" if body.cafe_mode else "false"
    if body.auto_start is not None:
        updates["auto_start"] = "true" if body.auto_start else "false"
    if body.start_minimized is not None:
        updates["start_minimized"] = "true" if body.start_minimized else "false"
    if body.notifications_enabled is not None:
        updates["notifications_enabled"] = "true" if body.notifications_enabled else "false"
    if body.push_notify_enabled is not None:
        updates["push_notify_enabled"] = "true" if body.push_notify_enabled else "false"
    if body.push_topic_url is not None:
        try:
            updates["push_topic_url"] = validate_push_topic_url(body.push_topic_url)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_PUSH_TOPIC_URL", "message": str(exc)},
            ) from exc
    if body.preferred_interface is not None:
        updates["preferred_interface"] = body.preferred_interface.strip() or "auto"
    if body.server_name is not None:
        updates["server_name"] = body.server_name.strip()
    if body.mdns_enabled is not None:
        updates["mdns_enabled"] = "true" if body.mdns_enabled else "false"
    if body.mdns_hostname is not None:
        updates["mdns_hostname"] = body.mdns_hostname.strip()
    if body.default_quality_mode is not None:
        qm = body.default_quality_mode.strip().lower()
        if qm not in ("original", "optimized"):
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "INVALID_QUALITY_MODE",
                    "message": "default_quality_mode must be 'original' or 'optimized'.",
                },
            )
        updates["default_quality_mode"] = qm
    if body.compression_max_edge is not None:
        updates["compression_max_edge"] = str(body.compression_max_edge)
    if body.compression_jpeg_quality is not None:
        updates["compression_jpeg_quality"] = str(body.compression_jpeg_quality)
    if body.language is not None:
        updates["language"] = body.language

    if updates:
        container.config.apply_settings_dict(updates)
        container.file_manager.ensure_storage_dirs()
        container.transfer_service.refresh_concurrency_limit()
        container.repo.set_settings(container.config.to_settings_dict())
        if container.config.mdns_enabled:
            lan_ip = resolve_advertised_ip(container.config.preferred_interface)
            container.mdns.update(
                lan_ip,
                container.config.port,
                base_hostname=container.config.mdns_hostname,
            )
        else:
            container.mdns.stop()
        container.events.publish("settings_updated", {"settings": container.config.to_settings_dict()})

    port_changed = body.port is not None and body.port != old_port
    return {
        "settings": container.config.to_settings_dict(),
        "port_changed": port_changed,
    }


@router.get("/system/status")
def get_system_status(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    return {
        "autostart_enabled": is_windows_autostart_enabled(),
        "firewall_rule_exists": check_windows_firewall_rule(container.config.port),
        "mdns_active": container.mdns.is_active,
        "mdns_hostname": container.mdns.active_hostname,
        "port": container.config.port,
    }


@router.post("/system/autostart")
def toggle_system_autostart(
    body: AutoStartRequest,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    ok, err = set_windows_autostart(enabled=body.enabled, start_minimized=body.start_minimized)
    if not ok:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "AUTOSTART_FAILED",
                "message": f"Failed to update Windows Run Registry: {err}",
            },
        )
    container.config.apply_settings_dict(
        {
            "auto_start": "true" if body.enabled else "false",
            "start_minimized": "true" if body.start_minimized else "false",
        }
    )
    container.repo.set_settings(container.config.to_settings_dict())
    return {
        "enabled": body.enabled,
        "autostart_enabled": is_windows_autostart_enabled(),
    }


@router.post("/system/firewall")
def setup_system_firewall(
    body: FirewallRequest | None = None,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    allow_uac = bool(body and body.allow_uac_prompt)
    ok, msg = configure_windows_firewall(container.config.port, allow_uac_prompt=allow_uac)
    if not ok:
        raise HTTPException(
            status_code=403,
            detail={"code": "FIREWALL_ELEVATION_REQUIRED", "message": msg},
        )
    return {
        "ok": True,
        "message": msg,
        "firewall_rule_exists": check_windows_firewall_rule(container.config.port),
    }


@router.post("/storage/clean-temp")
def clean_temp_files(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    removed = container.file_manager.cleanup_stale_temp_files(max_age_seconds=0)
    return {"removed_temp_files": removed}


@router.post("/settings/push/generate-topic")
def generate_push_topic(
    _container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    url = generate_random_ntfy_topic_url()
    return {
        "push_topic_url": url,
        "topic_name": extract_ntfy_topic_name(url),
    }


@router.post("/settings/push/test")
def test_push_notification(
    body: PushTestRequest | None = None,
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    raw_url = (
        body.push_topic_url
        if body is not None and body.push_topic_url is not None
        else container.config.push_topic_url
    )
    try:
        cleaned_url = validate_push_topic_url(raw_url)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_PUSH_TOPIC_URL", "message": str(exc)},
        ) from exc

    if not cleaned_url:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "PUSH_TOPIC_MISSING",
                "message": "Enter or generate a Push Notification Topic URL first.",
            },
        )

    ok, msg = send_push_notification(
        topic_url=cleaned_url,
        body="DLD QuickDrop: Test push notification from Windows PC.",
        title="DLD QuickDrop",
        priority="high",
    )
    if not ok:
        raise HTTPException(
            status_code=502,
            detail={"code": "PUSH_SEND_FAILED", "message": msg},
        )
    return {"ok": True, "message": msg, "topic_name": extract_ntfy_topic_name(cleaned_url)}
