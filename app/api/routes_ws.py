"""WebSocket endpoints for real-time local dashboard and authenticated iPhone receive notifications."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.security.tokens import constant_time_equals, hash_token

router = APIRouter(prefix="/api/v1", tags=["ws"])


@router.websocket("/ws/events")
async def websocket_events(websocket: WebSocket) -> None:
    container = websocket.app.state.container
    client_host = websocket.client.host if websocket.client else ""
    admin_key = (
        websocket.headers.get("x-local-admin-key")
        or websocket.query_params.get("admin_key")
        or ""
    )
    if client_host not in {"127.0.0.1", "::1", "testclient"} or not constant_time_equals(
        admin_key, container.config.local_admin_key
    ):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    loop = asyncio.get_running_loop()
    queue = container.events.subscribe_async(loop)
    try:
        await websocket.send_json({"type": "connected", "data": {"server_name": container.config.server_name}})
        while True:
            event = await queue.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        container.events.unsubscribe_async(queue)


@router.websocket("/device/ws")
async def websocket_device_events(websocket: WebSocket) -> None:
    """Authenticated WebSocket notifying an iPhone client of Windows -> iPhone transfers."""
    container = websocket.app.state.container
    auth_hdr = websocket.headers.get("authorization", "")
    raw_token = ""
    if auth_hdr.lower().startswith("bearer "):
        raw_token = auth_hdr[7:].strip()
    if not raw_token:
        raw_token = (websocket.query_params.get("token") or "").strip()

    if not raw_token:
        await websocket.close(code=1008)
        return

    device = container.repo.get_device_by_token_hash(hash_token(raw_token))
    if device is None or int(device["is_revoked"]) == 1 or int(device["is_connected"]) == 0:
        await websocket.close(code=1008)
        return

    device_id = device["id"]
    await websocket.accept()
    loop = asyncio.get_running_loop()
    queue = container.events.subscribe_async(loop)
    try:
        await websocket.send_json(
            {"type": "device_connected", "data": {"device_id": device_id, "server_name": container.config.server_name}}
        )
        while True:
            event = await queue.get()
            etype = event.get("type", "")
            data = event.get("data", {})
            if etype.startswith("outbound_") and data.get("device_id") == device_id:
                await websocket.send_json(event)
            elif etype in ("device_revoked", "device_disconnected") and data.get("device_id") == device_id:
                await websocket.send_json(event)
                await websocket.close(code=1008)
                break
    except WebSocketDisconnect:
        pass
    finally:
        container.events.unsubscribe_async(queue)
