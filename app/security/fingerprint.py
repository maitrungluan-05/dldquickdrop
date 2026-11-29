"""Deterministic device fingerprinting helpers for paired device deduplication."""

from __future__ import annotations

import hashlib
import re

_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_LOOPBACK_HOSTS = frozenset({"", "127.0.0.1", "::1", "localhost", "testclient"})


def sanitize_client_id(client_id: str | None) -> str:
    """Validate and normalize an optional browser-persisted client identifier."""
    cleaned = (client_id or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 128 or not _CLIENT_ID_RE.match(cleaned):
        return ""
    return cleaned


def normalize_user_agent(user_agent: str | None) -> str:
    """Extract a stable OS/device family token resilient to minor browser/OS updates."""
    ua = (user_agent or "").strip().lower()
    if not ua:
        return "generic"
    if "ipad" in ua:
        return "ipad-ipados"
    if "iphone" in ua:
        return "iphone-ios"
    if "ipod" in ua:
        return "ipod-ios"
    if "cfnetwork" in ua or "backgroundshortcutrunner" in ua or "shortcuts" in ua:
        return "ios-shortcut"
    if "android" in ua:
        return "android"
    if "macintosh" in ua or "mac os x" in ua:
        return "macos"
    if "windows" in ua:
        return "windows"
    if "linux" in ua:
        return "linux"
    stripped = re.sub(r"\d+(?:\.\d+)*", "", ua)
    return re.sub(r"\s+", " ", stripped).strip()[:48] or "generic"


def compute_device_fingerprint(
    client_id: str | None,
    user_agent: str | None,
    device_type: str | None,
    client_ip: str | None,
    device_name: str = "",
) -> str:
    """Compute a stable 32-char hex device fingerprint combining platform, UA, and IP/client_id."""
    dtype = (device_type or "unknown").strip().lower() or "unknown"
    ua_sig = normalize_user_agent(user_agent)
    ip = (client_ip or "").strip().lower()
    cid = sanitize_client_id(client_id)

    if ip not in _LOOPBACK_HOSTS:
        material = f"{dtype}|{ua_sig}|{ip}"
    else:
        discriminator = cid or (device_name or "").strip().lower() or "anonymous"
        material = f"{dtype}|{ua_sig}|{ip}|{discriminator}"

    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]
