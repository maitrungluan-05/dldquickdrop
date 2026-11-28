"""Cryptographic token generation and hashing utilities."""

from __future__ import annotations

import hashlib
import hmac
import secrets


def generate_pairing_code() -> str:
    """Generate a high-entropy URL-safe one-time pairing code (192-bit)."""
    return secrets.token_urlsafe(24)


def generate_device_token() -> str:
    """Generate a high-entropy persistent device bearer token (256-bit)."""
    return f"dld_{secrets.token_urlsafe(32)}"


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a pairing code or device token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
