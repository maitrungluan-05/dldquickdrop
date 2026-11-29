"""FastAPI application factory for DLD QuickDrop."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import (
    routes_devices,
    routes_health,
    routes_outbound,
    routes_pairing,
    routes_settings,
    routes_transfer,
    routes_ws,
)
from app.api.deps import AppContainer
from app.core.config import AppConfig
from app.core.events import EventBus
from app.core.logging_setup import setup_logging
from app.core.mdns import MDNSBroadcaster
from app.core.network import resolve_advertised_ip
from app.database.db import Database
from app.database.migrations import run_migrations
from app.database.repositories import QuickDropRepository
from app.security.rate_limit import RateLimiter
from app.services.outbound_service import OutboundService
from app.services.pairing_service import PairingService
from app.services.transfer_service import TransferService
from app.storage.file_manager import FileManager

logger = logging.getLogger("quickdrop.main")


def build_container(config: AppConfig | None = None) -> AppContainer:
    """Create and wire all core application services, database, and storage."""
    cfg = config or AppConfig()
    cfg.ensure_directories()
    setup_logging(cfg.logs_dir)

    db = Database(cfg.db_path)
    run_migrations(db)
    repo = QuickDropRepository(db)

    persisted_settings = repo.get_all_settings()
    if persisted_settings:
        cfg.apply_settings_dict(persisted_settings)
    else:
        repo.set_settings(cfg.to_settings_dict())

    events = EventBus()
    file_manager = FileManager(cfg)
    file_manager.cleanup_stale_temp_files(max_age_seconds=3600)

    mdns = MDNSBroadcaster(cfg.mdns_hostname)
    pairing_service = PairingService(cfg, repo, events, mdns=mdns)
    transfer_service = TransferService(cfg, repo, file_manager, events)
    outbound_service = OutboundService(cfg, repo, file_manager, events)
    rate_limiter = RateLimiter()

    return AppContainer(
        config=cfg,
        repo=repo,
        events=events,
        file_manager=file_manager,
        pairing_service=pairing_service,
        transfer_service=transfer_service,
        outbound_service=outbound_service,
        rate_limiter=rate_limiter,
        mdns=mdns,
    )


def create_app(container: AppContainer | None = None) -> FastAPI:
    """Create a configured FastAPI instance serving API routes and Web App fallback."""
    app_container = container or build_container()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async def _mdns_ip_watcher() -> None:
            try:
                while True:
                    await asyncio.sleep(15.0)
                    if app_container.config.mdns_enabled:
                        cur_ip = resolve_advertised_ip(app_container.config.preferred_interface)
                        await asyncio.to_thread(
                            app_container.mdns.update,
                            cur_ip,
                            app_container.config.port,
                            app_container.config.mdns_hostname,
                        )
                    idle_mins = app_container.config.idle_timeout_minutes
                    if idle_mins > 0:
                        revoked_list = await asyncio.to_thread(
                            app_container.repo.revoke_idle_devices,
                            idle_mins,
                        )
                        for dev in revoked_list:
                            logger.info(
                                "Auto-revoked idle device %s (%s) after %sm",
                                dev["name"],
                                dev["id"],
                                idle_mins,
                            )
                            app_container.events.publish(
                                "device_revoked",
                                {"device_id": dev["id"], "name": dev["name"], "reason": "idle_timeout"},
                            )
            except asyncio.CancelledError:
                return

        if app_container.config.mdns_enabled:
            lan_ip = resolve_advertised_ip(app_container.config.preferred_interface)
            await asyncio.to_thread(
                app_container.mdns.start,
                lan_ip,
                app_container.config.port,
                app_container.config.mdns_hostname,
            )
        logger.info(
            "DLD QuickDrop receiver initialized (port=%s, save_dir=%s, mdns=%s)",
            app_container.config.port,
            app_container.config.received_dir,
            app_container.mdns.active_hostname or "disabled",
        )
        watcher_task = asyncio.create_task(_mdns_ip_watcher())
        try:
            yield
        finally:
            watcher_task.cancel()
            await asyncio.gather(watcher_task, return_exceptions=True)
            await asyncio.to_thread(app_container.repo.revoke_temporary_devices)
            await asyncio.to_thread(app_container.mdns.stop)
            logger.info("DLD QuickDrop receiver shutting down")

    app = FastAPI(
        title="DLD QuickDrop",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.container = app_container

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict):
            payload = {"error": exc.detail}
        else:
            payload = {"error": {"code": "HTTP_ERROR", "message": str(exc.detail)}}
        return JSONResponse(status_code=exc.status_code, content=payload, headers=exc.headers)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected server error occurred. Check QuickDrop logs.",
                }
            },
        )

    app.include_router(routes_health.router)
    app.include_router(routes_pairing.router)
    app.include_router(routes_pairing.pair_router)
    app.include_router(routes_devices.router)
    app.include_router(routes_transfer.router)
    app.include_router(routes_outbound.router)
    app.include_router(routes_settings.router)
    app.include_router(routes_ws.router)

    frontend_dir: Path = app_container.config.frontend_dir
    if frontend_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(str(frontend_dir / "index.html"))

        @app.get("/setup", include_in_schema=False)
        def serve_setup() -> FileResponse:
            return FileResponse(str(frontend_dir / "setup.html"))

        @app.get("/pair", include_in_schema=False)
        def serve_pair() -> FileResponse:
            return FileResponse(str(frontend_dir / "setup.html"))

        @app.get("/manifest.json", include_in_schema=False)
        def serve_manifest() -> FileResponse:
            return FileResponse(
                str(frontend_dir / "manifest.json"),
                media_type="application/manifest+json",
            )

        @app.get("/sw.js", include_in_schema=False)
        def serve_sw() -> FileResponse:
            return FileResponse(
                str(frontend_dir / "sw.js"),
                media_type="application/javascript",
            )

    return app
