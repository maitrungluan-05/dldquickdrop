"""Health and localhost server status routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app import __version__
from app.api.deps import AppContainer, require_localhost_admin
from app.core.network import list_lan_ipv4_addresses, resolve_advertised_ip

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    """Minimal unauthenticated health probe without leaking internal state."""
    return {
        "status": "ok",
        "app": "DLD QuickDrop",
        "version": __version__,
    }


@router.get("/server/info")
def server_info(
    container: AppContainer = Depends(require_localhost_admin),
) -> dict:
    """Return LAN IP, candidate interfaces, dashboard stats, and storage summary."""
    ip = resolve_advertised_ip(container.config.preferred_interface)
    interfaces = list_lan_ipv4_addresses()
    stats = container.repo.get_dashboard_stats()
    storage = container.file_manager.get_storage_summary()
    base_url = container.pairing_service.get_base_url()
    fallback_url = container.pairing_service.get_fallback_ip_url()

    return {
        "status": "online",
        "version": __version__,
        "server_name": container.config.server_name,
        "local_ip": ip,
        "port": container.config.port,
        "base_url": base_url,
        "fallback_base_url": fallback_url,
        "mdns_active": container.mdns.is_active,
        "mdns_hostname": container.mdns.active_hostname,
        "interfaces": interfaces,
        "stats": stats,
        "storage": storage,
    }
