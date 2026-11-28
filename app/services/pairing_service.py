"""Device pairing, QR generation, and device lifecycle management."""

from __future__ import annotations

import io
import logging
from typing import Any

import qrcode

from app.core.config import AppConfig
from app.core.events import EventBus
from app.core.mdns import MDNSBroadcaster
from app.core.network import resolve_advertised_ip
from app.database.repositories import QuickDropRepository
from app.security.tokens import generate_device_token, generate_pairing_code, hash_token
from app.security.transport import TransportConfig, TransportMode
from app.services.push_notifier import extract_ntfy_topic_name

logger = logging.getLogger("quickdrop.pairing")


class PairingError(Exception):
    """Raised on pairing validation or claim failure."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class PairingService:
    """Manages one-time pairing sessions, QR codes, and paired device tokens."""

    def __init__(
        self,
        config: AppConfig,
        repo: QuickDropRepository,
        events: EventBus,
        mdns: MDNSBroadcaster | None = None,
    ) -> None:
        self.config = config
        self.repo = repo
        self.events = events
        self.mdns = mdns
        self._active_code: str | None = None
        self._active_session_id: str | None = None

    def get_transport(self) -> TransportConfig:
        try:
            mode = TransportMode(self.config.network_mode)
        except ValueError:
            mode = TransportMode.LAN_HTTP
        return TransportConfig(
            mode=mode,
            tls_cert_path=self.config.tls_cert_path,
            tls_key_path=self.config.tls_key_path,
        )

    def get_fallback_ip_url(self) -> str:
        ip = resolve_advertised_ip(self.config.preferred_interface)
        return self.get_transport().build_base_url(ip, self.config.port)

    def get_base_url(self) -> str:
        if self.config.mdns_enabled and self.mdns is not None and self.mdns.is_active and self.mdns.active_hostname:
            return self.get_transport().build_base_url(self.mdns.active_hostname, self.config.port)
        return self.get_fallback_ip_url()

    def create_session(self, ttl_seconds: int | None = None) -> dict[str, Any]:
        ttl = ttl_seconds or self.config.pairing_ttl_seconds
        raw_code = generate_pairing_code()
        code_hash = hash_token(raw_code)
        session = self.repo.create_pairing_session(code_hash=code_hash, ttl_seconds=ttl)

        self._active_code = raw_code
        self._active_session_id = session["id"]

        base_url = self.get_base_url()
        fallback_base = self.get_fallback_ip_url()
        setup_url = f"{base_url}/setup?code={raw_code}"
        info = {
            "session_id": session["id"],
            "status": session["status"],
            "created_at": session["created_at"],
            "expires_at": session["expires_at"],
            "ttl_seconds": ttl,
            "code": raw_code,
            "setup_url": setup_url,
            "fallback_setup_url": f"{fallback_base}/setup?code={raw_code}",
            "base_url": base_url,
            "fallback_base_url": fallback_base,
            "mdns_active": bool(self.mdns and self.mdns.is_active),
            "mdns_hostname": self.mdns.active_hostname if self.mdns else None,
        }
        logger.info("Created new pairing session %s (expires %s)", session["id"], session["expires_at"])
        self.events.publish(
            "pairing_session_updated",
            {
                "session_id": session["id"],
                "status": "active",
                "expires_at": session["expires_at"],
            },
        )
        return info

    def get_active_session_info(self) -> dict[str, Any] | None:
        session = self.repo.get_active_pairing_session()
        if not session:
            self._active_code = None
            self._active_session_id = None
            return None

        base_url = self.get_base_url()
        fallback_base = self.get_fallback_ip_url()
        setup_url = None
        fallback_setup_url = None
        code = None
        if self._active_session_id == session["id"] and self._active_code:
            code = self._active_code
            setup_url = f"{base_url}/setup?code={code}"
            fallback_setup_url = f"{fallback_base}/setup?code={code}"

        return {
            "session_id": session["id"],
            "status": session["status"],
            "created_at": session["created_at"],
            "expires_at": session["expires_at"],
            "code": code,
            "setup_url": setup_url,
            "fallback_setup_url": fallback_setup_url,
            "base_url": base_url,
            "fallback_base_url": fallback_base,
            "mdns_active": bool(self.mdns and self.mdns.is_active),
            "mdns_hostname": self.mdns.active_hostname if self.mdns else None,
        }

    def render_qr_png(self, setup_url: str | None = None) -> bytes:
        target_url = setup_url
        if not target_url:
            active = self.get_active_session_info()
            if not active or not active.get("setup_url"):
                active = self.create_session()
            target_url = active["setup_url"]

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=3,
        )
        qr.add_data(target_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0B1120", back_color="#F8FAFC")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def claim_session(
        self,
        code: str,
        device_name: str,
        device_type: str,
        user_agent: str,
        client_ip: str,
    ) -> dict[str, Any]:
        cleaned_code = (code or "").strip()
        if not cleaned_code or len(cleaned_code) < 8:
            raise PairingError("PAIRING_CODE_INVALID", "Invalid pairing code.", status_code=400)

        cleaned_name = (device_name or "iPhone").strip()[:64] or "iPhone"
        cleaned_type = (device_type or "iOS").strip()[:32] or "iOS"

        raw_token = generate_device_token()
        token_hash = hash_token(raw_token)
        token_prefix = raw_token[:10]
        code_hash = hash_token(cleaned_code)

        status, device = self.repo.claim_pairing_session_and_create_device(
            code_hash=code_hash,
            device_name=cleaned_name,
            device_type=cleaned_type,
            user_agent=(user_agent or "")[:256],
            token_hash=token_hash,
            token_prefix=token_prefix,
            client_ip=client_ip,
        )

        if status == "invalid":
            raise PairingError(
                "PAIRING_CODE_INVALID",
                "Pairing code is invalid. Scan a fresh QR code from DLD QuickDrop on Windows.",
                status_code=404,
            )
        if status == "expired":
            raise PairingError(
                "PAIRING_CODE_EXPIRED",
                "Pairing code has expired. Generate a new QR code on Windows.",
                status_code=410,
            )
        if status == "already_claimed":
            raise PairingError(
                "PAIRING_CODE_USED",
                "This pairing code has already been used. Generate a new QR code on Windows.",
                status_code=409,
            )
        if status == "revoked" or device is None:
            raise PairingError(
                "PAIRING_CODE_REVOKED",
                "This pairing session is no longer active. Generate a new QR code on Windows.",
                status_code=410,
            )

        self._active_code = None
        self._active_session_id = None

        base_url = self.get_base_url()
        fallback_base = self.get_fallback_ip_url()
        logger.info("Device paired: %s (%s) from %s", device["name"], device["id"], client_ip)
        self.events.publish(
            "device_paired",
            {
                "device_id": device["id"],
                "name": device["name"],
                "device_type": device["device_type"],
                "last_ip": client_ip,
            },
        )
        self.events.publish("pairing_session_updated", {"status": "claimed"})

        return {
            "device_id": device["id"],
            "device_name": device["name"],
            "device_type": device["device_type"],
            "device_token": raw_token,
            "server_name": self.config.server_name,
            "base_url": base_url,
            "fallback_base_url": fallback_base,
            "mdns_active": bool(self.mdns and self.mdns.is_active),
            "mdns_hostname": self.mdns.active_hostname if self.mdns else None,
            "upload_url": f"{base_url}/api/v1/upload",
            "fallback_upload_url": f"{fallback_base}/api/v1/upload",
            "pull_url": f"{base_url}/api/v1/outbound/shortcut/pull",
            "fallback_pull_url": f"{fallback_base}/api/v1/outbound/shortcut/pull",
            "raw_upload_url": f"{base_url}/api/v1/upload/raw",
            "verify_url": f"{base_url}/api/v1/auth/verify",
            "max_file_size_mb": self.config.max_file_size_mb,
            "push_notify_enabled": self.config.push_notify_enabled,
            "push_topic_url": self.config.push_topic_url if self.config.push_notify_enabled else "",
            "push_topic_name": (
                extract_ntfy_topic_name(self.config.push_topic_url)
                if self.config.push_notify_enabled
                else ""
            ),
        }

    def revoke_all_sessions(self) -> int:
        self._active_code = None
        self._active_session_id = None
        count = self.repo.revoke_active_pairing_sessions()
        self.events.publish("pairing_session_updated", {"status": "revoked"})
        return count

    def disconnect_device(self, device_id: str, connected: bool = False) -> dict[str, Any] | None:
        device = self.repo.set_device_connected(device_id, connected=connected)
        if device:
            self.events.publish(
                "device_disconnected" if not connected else "device_reconnected",
                {"device_id": device_id, "name": device["name"]},
            )
        return device

    def revoke_device(self, device_id: str) -> dict[str, Any] | None:
        device = self.repo.revoke_device(device_id)
        if device:
            logger.info("Revoked device %s (%s)", device["name"], device_id)
            self.events.publish("device_revoked", {"device_id": device_id, "name": device["name"]})
        return device
