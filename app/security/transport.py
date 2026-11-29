"""Transport abstraction enabling future remote tunnel / TLS modes without rewrites."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class TransportMode(str, Enum):
    LAN_HTTP = "lan_http"
    LAN_HTTPS_CUSTOM = "lan_https_custom"
    FUTURE_REMOTE_TUNNEL = "future_remote_tunnel"


@dataclass
class TransportConfig:
    mode: TransportMode = TransportMode.LAN_HTTP
    tls_cert_path: str = ""
    tls_key_path: str = ""

    @property
    def scheme(self) -> str:
        if self.mode == TransportMode.LAN_HTTPS_CUSTOM and self.has_valid_tls_files():
            return "https"
        return "http"

    def has_valid_tls_files(self) -> bool:
        if not self.tls_cert_path or not self.tls_key_path:
            return False
        return Path(self.tls_cert_path).is_file() and Path(self.tls_key_path).is_file()

    def build_base_url(self, host: str, port: int) -> str:
        clean_host = re.sub(r"\s+", "", (host or "").strip()).rstrip("./")
        return f"{self.scheme}://{clean_host}:{int(port)}"
