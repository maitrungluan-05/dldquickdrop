"""Embedded Uvicorn server lifecycle controller for Desktop GUI."""

from __future__ import annotations

import logging
import threading
import time

import uvicorn
from fastapi import FastAPI

from app.core.config import AppConfig
from app.core.events import EventBus
from app.core.network import is_port_available

logger = logging.getLogger("quickdrop.server")


class ServerRunner:
    """Runs FastAPI via Uvicorn in a dedicated background thread."""

    def __init__(self, app: FastAPI, config: AppConfig, events: EventBus) -> None:
        self.app = app
        self.config = config
        self.events = events
        self._thread: threading.Thread | None = None
        self._server: uvicorn.Server | None = None
        self._lock = threading.Lock()
        self.last_error: str | None = None
        self.running: bool = False

    def start(self) -> tuple[bool, str | None]:
        with self._lock:
            if self.running and self._thread and self._thread.is_alive():
                return True, None

            ok, err = is_port_available(self.config.bind_host, self.config.port)
            if not ok:
                msg = (
                    f"Port {self.config.port} is already in use ({err}). "
                    "Choose a different port in Settings."
                )
                self.last_error = msg
                self.running = False
                self.events.publish("server_status", {"running": False, "error": msg})
                logger.error(msg)
                return False, msg

            transport = self.app.state.container.pairing_service.get_transport()
            ssl_kwargs = {}
            if transport.scheme == "https":
                ssl_kwargs = {
                    "ssl_certfile": transport.tls_cert_path,
                    "ssl_keyfile": transport.tls_key_path,
                }

            uv_config = uvicorn.Config(
                app=self.app,
                host=self.config.bind_host,
                port=self.config.port,
                log_config=None,
                access_log=False,
                timeout_keep_alive=300,
                **ssl_kwargs,
            )
            server = uvicorn.Server(uv_config)
            self._server = server
            self.last_error = None

            def _serve() -> None:
                try:
                    self.running = True
                    self.events.publish(
                        "server_status",
                        {"running": True, "port": self.config.port, "error": None},
                    )
                    server.run()
                except Exception as exc:
                    self.last_error = str(exc)
                    logger.exception("Embedded Uvicorn crashed: %s", exc)
                    self.events.publish(
                        "server_status",
                        {"running": False, "error": self.last_error},
                    )
                finally:
                    self.running = False
                    self.events.publish("server_status", {"running": False, "error": self.last_error})

            self._thread = threading.Thread(target=_serve, name="QuickDropUvicorn", daemon=True)
            self._thread.start()

            # Wait briefly for server socket startup
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if server.started:
                    return True, None
                if not self._thread.is_alive():
                    return False, self.last_error or "Server failed to start."
                time.sleep(0.05)

            return server.started, self.last_error

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            if self._server is not None:
                self._server.should_exit = True
            if self._thread is not None and self._thread.is_alive():
                self._thread.join(timeout=timeout)
            self._server = None
            self._thread = None
            self.running = False

    def restart(self) -> tuple[bool, str | None]:
        self.stop()
        return self.start()
