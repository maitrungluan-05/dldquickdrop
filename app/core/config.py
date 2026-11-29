"""Application configuration, paths, and runtime state."""

from __future__ import annotations

import os
import secrets
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from app.core.i18n import detect_system_language, normalize_language


def _detect_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def _detect_bundle_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS).resolve()
    return _detect_base_dir()


@dataclass
class AppConfig:
    """Mutable runtime configuration hydrated from defaults, .env, env vars, and SQLite settings."""

    base_dir: Path = field(default_factory=_detect_base_dir)
    bundle_dir: Path = field(default_factory=_detect_bundle_dir)
    data_dir: Path = field(init=False)
    received_dir: Path = field(init=False)
    photos_dir: Path | None = None
    logs_dir: Path = field(init=False)
    frontend_dir: Path = field(init=False)
    db_path: Path = field(init=False)
    thumbs_dir: Path = field(init=False)
    outbound_dir: Path = field(init=False)

    bind_host: str = "0.0.0.0"
    port: int = 8765
    server_name: str = field(default_factory=lambda: os.environ.get("COMPUTERNAME", "DLD-PC"))
    max_file_size_mb: int = 5120
    max_concurrent_uploads: int = 6
    pairing_ttl_seconds: int = 90
    max_paired_devices: int = 2
    require_pairing_approval: bool = True
    idle_timeout_minutes: int = 0
    cafe_mode: bool = False
    auto_start: bool = False
    start_minimized: bool = False
    notifications_enabled: bool = True
    notification_debounce_sec: float = 2.5
    push_notify_enabled: bool = False
    push_topic_url: str = ""
    preferred_interface: str = "auto"
    network_mode: str = "lan_http"
    mdns_enabled: bool = True
    mdns_hostname: str = "dld-quickdrop"
    default_quality_mode: str = "original"
    compression_max_edge: int = 2560
    compression_jpeg_quality: int = 83
    language: str = field(default_factory=detect_system_language)
    tls_cert_path: str = ""
    tls_key_path: str = ""

    local_admin_key: str = field(default_factory=lambda: secrets.token_urlsafe(32))

    def __post_init__(self) -> None:
        dotenv_path = self.base_dir / ".env"
        if dotenv_path.is_file():
            load_dotenv(dotenv_path=dotenv_path, override=False)

        env_data = os.environ.get("DLD_DATA_DIR")
        env_received = os.environ.get("DLD_RECEIVED_DIR")
        env_logs = os.environ.get("DLD_LOGS_DIR")

        if env_data:
            self.data_dir = Path(env_data).resolve()
        elif sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
            self.data_dir = (Path(os.environ["LOCALAPPDATA"]) / "DLD-QuickDrop" / "data").resolve()
        else:
            self.data_dir = (self.base_dir / "data").resolve()

        self.received_dir = (
            Path(env_received).resolve() if env_received else (self.base_dir / "received").resolve()
        )
        self.logs_dir = Path(env_logs).resolve() if env_logs else (self.base_dir / "logs").resolve()
        self.frontend_dir = (self.bundle_dir / "frontend").resolve()
        self.db_path = self.data_dir / "quickdrop.db"
        self.thumbs_dir = self.data_dir / "thumbs"
        self.outbound_dir = self.data_dir / "outbound"

        # Apply optional environment overrides
        env_port = os.environ.get("DLD_PORT")
        if env_port and env_port.isdigit() and 1024 <= int(env_port) <= 65535:
            self.port = int(env_port)
        env_mdns = os.environ.get("DLD_MDNS_ENABLED")
        if env_mdns is not None:
            self.mdns_enabled = env_mdns.strip().lower() not in ("0", "false", "no")
        if os.environ.get("DLD_DISABLE_MDNS", "").strip().lower() in ("1", "true", "yes"):
            self.mdns_enabled = False
        env_host = os.environ.get("DLD_MDNS_HOSTNAME", "").strip()
        if env_host:
            self.mdns_hostname = env_host
        env_qm = os.environ.get("DLD_DEFAULT_QUALITY_MODE", "").strip().lower()
        if env_qm in ("original", "optimized"):
            self.default_quality_mode = env_qm
        env_lang = os.environ.get("DLD_LANGUAGE", "").strip()
        if env_lang:
            self.language = normalize_language(env_lang, default=self.language)
        env_push_enabled = os.environ.get("DLD_PUSH_NOTIFY_ENABLED")
        if env_push_enabled is not None:
            self.push_notify_enabled = env_push_enabled.strip().lower() in ("1", "true", "yes")
        env_push_topic = os.environ.get("DLD_PUSH_TOPIC_URL", "").strip()
        if env_push_topic:
            from app.services.push_notifier import validate_push_topic_url

            try:
                self.push_topic_url = validate_push_topic_url(env_push_topic)
            except ValueError:
                pass

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        # Preserve legacy DB once if migrating from earlier folder names into %LOCALAPPDATA%\DLD-QuickDrop\data
        if not os.environ.get("DLD_DATA_DIR") and not self.db_path.exists():
            candidates = [(self.base_dir / "data" / "quickdrop.db").resolve()]
            if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
                candidates.insert(
                    0,
                    (Path(os.environ["LOCALAPPDATA"]) / "DLDQuickDrop" / "data" / "quickdrop.db").resolve(),
                )
            for legacy_db in candidates:
                if legacy_db.is_file() and legacy_db != self.db_path:
                    try:
                        shutil.copy2(legacy_db, self.db_path)
                        break
                    except OSError:
                        pass
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)
        self.outbound_dir.mkdir(parents=True, exist_ok=True)
        self.received_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    @property
    def max_file_size_bytes(self) -> int:
        if self.max_file_size_mb <= 0:
            return 0
        return int(self.max_file_size_mb) * 1024 * 1024

    def apply_settings_dict(self, raw: dict[str, str]) -> None:
        """Apply persisted string key/value settings safely."""
        if "save_directory" in raw and raw["save_directory"].strip():
            self.received_dir = Path(raw["save_directory"].strip()).expanduser().resolve()
            self.received_dir.mkdir(parents=True, exist_ok=True)
        if "photos_directory" in raw:
            pdir = raw["photos_directory"].strip()
            if pdir:
                self.photos_dir = Path(pdir).expanduser().resolve()
                self.photos_dir.mkdir(parents=True, exist_ok=True)
            else:
                self.photos_dir = None
        if "port" in raw:
            try:
                p = int(raw["port"])
                if 1024 <= p <= 65535:
                    self.port = p
            except ValueError:
                pass
        if "max_file_size_mb" in raw:
            try:
                m = int(raw["max_file_size_mb"])
                if m == 0 or 10 <= m <= 102400:
                    self.max_file_size_mb = m
            except ValueError:
                pass
        if "max_concurrent_uploads" in raw:
            try:
                c = int(raw["max_concurrent_uploads"])
                if 1 <= c <= 16:
                    self.max_concurrent_uploads = c
            except ValueError:
                pass
        if "pairing_ttl_seconds" in raw:
            try:
                t = int(raw["pairing_ttl_seconds"])
                if 30 <= t <= 1800:
                    self.pairing_ttl_seconds = t
            except ValueError:
                pass
        if "max_paired_devices" in raw:
            try:
                m = int(raw["max_paired_devices"])
                if 1 <= m <= 20:
                    self.max_paired_devices = m
            except ValueError:
                pass
        if "require_pairing_approval" in raw:
            self.require_pairing_approval = raw["require_pairing_approval"].lower() == "true"
        if "idle_timeout_minutes" in raw:
            try:
                idle_m = int(raw["idle_timeout_minutes"])
                if 0 <= idle_m <= 1440:
                    self.idle_timeout_minutes = idle_m
            except ValueError:
                pass
        if "cafe_mode" in raw:
            self.cafe_mode = raw["cafe_mode"].lower() == "true"
        if "auto_start" in raw:
            self.auto_start = raw["auto_start"].lower() == "true"
        if "start_minimized" in raw:
            self.start_minimized = raw["start_minimized"].lower() == "true"
        if "notifications_enabled" in raw:
            self.notifications_enabled = raw["notifications_enabled"].lower() == "true"
        if "push_notify_enabled" in raw:
            self.push_notify_enabled = raw["push_notify_enabled"].lower() == "true"
        if "push_topic_url" in raw:
            from app.services.push_notifier import validate_push_topic_url

            try:
                self.push_topic_url = validate_push_topic_url(raw["push_topic_url"])
            except ValueError:
                pass
        if "preferred_interface" in raw and raw["preferred_interface"].strip():
            self.preferred_interface = raw["preferred_interface"].strip()
        if "server_name" in raw and raw["server_name"].strip():
            self.server_name = raw["server_name"].strip()[:64]
        if "network_mode" in raw and raw["network_mode"].strip():
            self.network_mode = raw["network_mode"].strip()
        if "mdns_enabled" in raw:
            self.mdns_enabled = raw["mdns_enabled"].lower() == "true"
        if "mdns_hostname" in raw and raw["mdns_hostname"].strip():
            self.mdns_hostname = raw["mdns_hostname"].strip()[:48]
        if "default_quality_mode" in raw:
            qm = raw["default_quality_mode"].strip().lower()
            if qm in ("original", "optimized"):
                self.default_quality_mode = qm
        if "compression_max_edge" in raw:
            try:
                edge = int(raw["compression_max_edge"])
                if 1280 <= edge <= 4096:
                    self.compression_max_edge = edge
            except ValueError:
                pass
        if "compression_jpeg_quality" in raw:
            try:
                q = int(raw["compression_jpeg_quality"])
                if 60 <= q <= 95:
                    self.compression_jpeg_quality = q
            except ValueError:
                pass
        if "language" in raw and raw["language"].strip():
            self.language = normalize_language(raw["language"], default=self.language)

    def to_settings_dict(self) -> dict[str, str]:
        return {
            "save_directory": str(self.received_dir),
            "photos_directory": str(self.photos_dir) if self.photos_dir else "",
            "port": str(self.port),
            "max_file_size_mb": str(self.max_file_size_mb),
            "max_concurrent_uploads": str(self.max_concurrent_uploads),
            "pairing_ttl_seconds": str(self.pairing_ttl_seconds),
            "max_paired_devices": str(self.max_paired_devices),
            "require_pairing_approval": "true" if self.require_pairing_approval else "false",
            "idle_timeout_minutes": str(self.idle_timeout_minutes),
            "cafe_mode": "true" if self.cafe_mode else "false",
            "auto_start": "true" if self.auto_start else "false",
            "start_minimized": "true" if self.start_minimized else "false",
            "notifications_enabled": "true" if self.notifications_enabled else "false",
            "push_notify_enabled": "true" if self.push_notify_enabled else "false",
            "push_topic_url": self.push_topic_url,
            "preferred_interface": self.preferred_interface,
            "server_name": self.server_name,
            "network_mode": self.network_mode,
            "mdns_enabled": "true" if self.mdns_enabled else "false",
            "mdns_hostname": self.mdns_hostname,
            "default_quality_mode": self.default_quality_mode,
            "compression_max_edge": str(self.compression_max_edge),
            "compression_jpeg_quality": str(self.compression_jpeg_quality),
            "language": self.language,
        }
