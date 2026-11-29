"""Zero-config mDNS / Bonjour local service broadcaster for DLD QuickDrop (.local discovery)."""

from __future__ import annotations

import logging
import re
import socket
import threading

from zeroconf import IPVersion, NonUniqueNameException, ServiceInfo, Zeroconf

from app import __version__

logger = logging.getLogger("quickdrop.mdns")

_HOSTNAME_CLEAN_RE = re.compile(r"[^a-z0-9-]+")


def sanitize_mdns_hostname(raw: str | None) -> str:
    """Normalize an mDNS host label (without .local suffix)."""
    val = (raw or "").strip().lower()
    if val.endswith(".local"):
        val = val[:-6]
    val = _HOSTNAME_CLEAN_RE.sub("-", val).strip("-")
    if not val:
        return "dld-quickdrop"
    return val[:48]


class MDNSBroadcaster:
    """Broadcasts _http._tcp.local. so iOS devices resolve dld-quickdrop.local automatically."""

    def __init__(self, base_hostname: str = "dld-quickdrop") -> None:
        self._lock = threading.Lock()
        self._base_hostname = sanitize_mdns_hostname(base_hostname)
        self._zeroconf: Zeroconf | None = None
        self._service_info: ServiceInfo | None = None
        self._active_hostname: str | None = None
        self._active_ip: str | None = None
        self._active_port: int | None = None
        self._last_error: str | None = None

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._zeroconf is not None and self._service_info is not None

    @property
    def active_hostname(self) -> str | None:
        with self._lock:
            return self._active_hostname

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    def set_base_hostname(self, hostname: str) -> None:
        with self._lock:
            self._base_hostname = sanitize_mdns_hostname(hostname)

    def start(self, ip: str, port: int, base_hostname: str | None = None) -> bool:
        """Start or restart mDNS advertisement for (ip, port)."""
        with self._lock:
            if base_hostname is not None:
                self._base_hostname = sanitize_mdns_hostname(base_hostname)
            self._stop_locked()

            if not ip or ip.startswith("127."):
                self._last_error = "No non-loopback LAN IPv4 available for mDNS."
                return False

            try:
                addr_bytes = socket.inet_aton(ip)
            except OSError as exc:
                self._last_error = f"Invalid LAN IPv4 for mDNS ({ip}): {exc}"
                return False

            zc: Zeroconf | None = None
            try:
                zc = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
            except Exception:
                try:
                    zc = Zeroconf(ip_version=IPVersion.V4Only)
                except Exception as exc:
                    self._last_error = str(exc)
                    logger.warning("mDNS initialization skipped (%s)", exc)
                    return False

            registered = False
            for idx in range(1, 11):
                label = self._base_hostname if idx == 1 else f"{self._base_hostname}-{idx}"
                fqdn = f"{label}.local."
                if label == "dld-quickdrop" and idx == 1:
                    service_name = "DLD QuickDrop._http._tcp.local."
                elif idx == 1:
                    service_name = f"DLD QuickDrop ({label})._http._tcp.local."
                else:
                    service_name = f"DLD QuickDrop ({label} {idx})._http._tcp.local."
                info = ServiceInfo(
                    type_="_http._tcp.local.",
                    name=service_name,
                    addresses=[addr_bytes],
                    port=port,
                    properties={
                        b"app": b"DLD QuickDrop",
                        b"version": __version__.encode("utf-8"),
                        b"path": b"/",
                    },
                    server=fqdn,
                    host_ttl=120,
                    other_ttl=120,
                )
                try:
                    try:
                        zc.register_service(info, cooperating_responders=True)
                    except TypeError:
                        zc.register_service(info)
                    self._zeroconf = zc
                    self._service_info = info
                    self._active_hostname = f"{label}.local"
                    self._active_ip = ip
                    self._active_port = port
                    self._last_error = None
                    registered = True
                    logger.info("mDNS active: http://%s:%d -> %s", self._active_hostname, port, ip)
                    break
                except NonUniqueNameException:
                    continue
                except Exception as exc:
                    self._last_error = str(exc)
                    logger.warning("mDNS registration failed (%s): %s", fqdn, exc)
                    break

            if not registered:
                try:
                    zc.close()
                except Exception:
                    pass
                self._zeroconf = None
                self._service_info = None
                self._active_hostname = None
                return False

            return True

    def update(self, ip: str, port: int, base_hostname: str | None = None) -> bool:
        with self._lock:
            target_label = (
                sanitize_mdns_hostname(base_hostname)
                if base_hostname is not None
                else self._base_hostname
            )
            if (
                self._zeroconf is not None
                and self._service_info is not None
                and self._active_ip == ip
                and self._active_port == port
                and self._base_hostname == target_label
            ):
                return True
        return self.start(ip, port, base_hostname=base_hostname)

    def _stop_locked(self) -> None:
        if self._zeroconf is not None:
            try:
                if self._service_info is not None:
                    self._zeroconf.unregister_service(self._service_info)
            except Exception:
                pass
            try:
                self._zeroconf.close()
            except Exception:
                pass
        self._zeroconf = None
        self._service_info = None
        self._active_hostname = None
        self._active_ip = None
        self._active_port = None

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()
            logger.info("mDNS broadcaster stopped")
