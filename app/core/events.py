"""Thread-safe EventBus bridging FastAPI async tasks, WebSockets, and Qt UI."""

from __future__ import annotations

import asyncio
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger("quickdrop.events")


class EventBus:
    """Publishes real-time transfer, pairing, and server events to subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sync_listeners: list[Callable[[dict[str, Any]], None]] = []
        self._async_queues: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []

    def subscribe_sync(self, callback: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if callback not in self._sync_listeners:
                self._sync_listeners.append(callback)

    def unsubscribe_sync(self, callback: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if callback in self._sync_listeners:
                self._sync_listeners.remove(callback)

    def subscribe_async(
        self, loop: asyncio.AbstractEventLoop
    ) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        with self._lock:
            self._async_queues.append((loop, queue))
        return queue

    def unsubscribe_async(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._async_queues = [
                (lp, q) for (lp, q) in self._async_queues if q is not queue
            ]

    def publish(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        event = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": payload or {},
        }
        with self._lock:
            sync_copy = list(self._sync_listeners)
            async_copy = list(self._async_queues)

        for callback in sync_copy:
            try:
                callback(event)
            except Exception as exc:
                logger.warning("Sync event listener error (%s): %s", event_type, exc)

        for loop, queue in async_copy:
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(_put_nowait_drop_oldest, queue, event)
            except RuntimeError:
                pass


def _put_nowait_drop_oldest(queue: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        pass
