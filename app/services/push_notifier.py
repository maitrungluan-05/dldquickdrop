"""Asynchronous push notification helper for ntfy-compatible iPhone alerts."""

from __future__ import annotations

import logging
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger("quickdrop.push")


def generate_random_ntfy_topic_url(base_host: str = "https://ntfy.sh") -> str:
    """Generate a private random ntfy topic URL for one-click open-source setup."""
    return f"{base_host.rstrip('/')}/dld-quickdrop-{secrets.token_hex(8)}"


def validate_push_topic_url(raw_url: str) -> str:
    """Validate and normalize an HTTP(S) push notification topic URL."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError("Push Topic URL cannot contain spaces or control characters.")

    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Push Topic URL must start with https:// or http://.")
    if not parsed.netloc:
        raise ValueError("Push Topic URL must include a valid host (e.g. https://ntfy.sh/<topic>).")

    topic_segment = parsed.path.strip("/")
    if not topic_segment:
        raise ValueError("Push Topic URL must include a topic name path (e.g. https://ntfy.sh/my-secret-topic).")

    return cleaned


def extract_ntfy_topic_name(topic_url: str) -> str:
    """Extract the trailing ntfy topic name from a topic URL."""
    cleaned = (topic_url or "").strip()
    if not cleaned:
        return ""
    parsed = urllib.parse.urlparse(cleaned)
    parts = [seg for seg in parsed.path.split("/") if seg]
    return parts[-1] if parts else ""


def redact_topic_url(topic_url: str) -> str:
    """Mask the secret topic segment when writing logs."""
    cleaned = (topic_url or "").strip()
    if not cleaned:
        return "[EMPTY]"
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/[REDACTED]"
    return "[REDACTED]"


def send_push_notification(
    topic_url: str,
    body: str,
    title: str = "DLD QuickDrop",
    priority: str = "high",
    timeout: float = 6.0,
) -> tuple[bool, str]:
    """Send a synchronous HTTP POST push notification (run from background worker)."""
    try:
        cleaned_url = validate_push_topic_url(topic_url)
    except ValueError as exc:
        return False, str(exc)

    if not cleaned_url:
        return False, "Push Topic URL is not configured."

    req = urllib.request.Request(
        url=cleaned_url,
        data=body.encode("utf-8"),
        method="POST",
        headers={
            "Title": title,
            "Priority": priority,
            "Content-Type": "text/plain; charset=utf-8",
        },
    )

    masked_url = redact_topic_url(cleaned_url)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if 200 <= int(status) < 300:
                logger.info("Sent push notification to %s (HTTP %s)", masked_url, status)
                return True, "Notification sent."
            msg = f"Push server returned HTTP {status}"
            logger.warning("Push notification failed for %s: %s", masked_url, msg)
            return False, msg
    except urllib.error.HTTPError as exc:
        msg = f"HTTP {exc.code}: {exc.reason}"
        logger.warning("Push notification HTTP error for %s: %s", masked_url, msg)
        return False, msg
    except (urllib.error.URLError, OSError, ValueError) as exc:
        msg = str(exc)
        logger.warning("Push notification error for %s: %s", masked_url, msg)
        return False, msg


def send_outbound_push_async(
    topic_url: str,
    file_count: int,
    total_bytes: int,
    timeout: float = 6.0,
) -> threading.Thread:
    """Fire-and-forget daemon thread notifying iPhone of pending outbound files."""
    total_size_mb = f"{max(0, int(total_bytes)) / (1024 * 1024):.2f}"
    body = f"PC muốn gửi {file_count} file ({total_size_mb} MB) cho bạn."

    worker = threading.Thread(
        target=send_push_notification,
        kwargs={
            "topic_url": topic_url,
            "body": body,
            "title": "DLD QuickDrop",
            "priority": "high",
            "timeout": timeout,
        },
        daemon=True,
    )
    worker.start()
    return worker
