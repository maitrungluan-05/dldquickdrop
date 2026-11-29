"""Structured logging setup with automatic token and secret redaction."""

from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\bdld_[A-Za-z0-9_-]{8,}"), "dld_[REDACTED]"),
    (re.compile(r"((?:code|dl_token|token)=)[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(
            r"((?:X-QuickDrop-Token|X-Local-Admin-Key|device_token|admin_key|download_token|dl_token|token|secret|key)\s*[:=]\s*['\"]?)[A-Za-z0-9._~+/=-]{12,}",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
]


def redact_secrets(text: str) -> str:
    """Redact bearer tokens, pairing codes, and admin keys from a log string."""
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class TokenRedactionFilter(logging.Filter):
    """Logging filter that scrubs sensitive credentials before formatting."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg) if isinstance(arg, str) else arg for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def setup_logging(logs_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure root logger for DLD QuickDrop with rotating file + optional console output."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "quickdrop.log"

    root_logger = logging.getLogger("quickdrop")
    root_logger.setLevel(level)
    root_logger.propagate = False

    # Clear existing handlers when re-initializing (e.g., tests or restarts)
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = TokenRedactionFilter()

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)
    root_logger.addHandler(file_handler)

    # In PyInstaller --windowed builds sys.stdout/stderr may be None
    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)
        stream_handler.addFilter(redactor)
        root_logger.addHandler(stream_handler)

    return root_logger
