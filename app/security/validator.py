"""Filename sanitization, extension policy, magic-byte checks, and path confinement."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

CATEGORY_EXTENSIONS: dict[str, set[str]] = {
    "photos": {
        ".jpg",
        ".jpeg",
        ".png",
        ".heic",
        ".heif",
        ".webp",
        ".gif",
        ".bmp",
        ".tif",
        ".tiff",
        ".dng",
        ".raw",
        ".avif",
    },
    "videos": {
        ".mp4",
        ".mov",
        ".m4v",
        ".avi",
        ".mkv",
        ".webm",
        ".3gp",
    },
    "files": {
        ".pdf",
        ".zip",
        ".rar",
        ".7z",
        ".tar",
        ".gz",
        ".txt",
        ".md",
        ".csv",
        ".json",
        ".xml",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".rtf",
        ".epub",
        ".mp3",
        ".m4a",
        ".wav",
        ".flac",
        ".aac",
        ".ogg",
        ".vcf",
        ".ics",
        ".pages",
        ".numbers",
        ".key",
    },
}

ALL_ALLOWED_EXTENSIONS: set[str] = set().union(*CATEGORY_EXTENSIONS.values())

BLOCKED_EXTENSIONS: set[str] = {
    ".exe",
    ".bat",
    ".cmd",
    ".com",
    ".msi",
    ".scr",
    ".pif",
    ".vbs",
    ".vbe",
    ".js",
    ".jse",
    ".wsf",
    ".wsh",
    ".ps1",
    ".psm1",
    ".reg",
    ".hta",
    ".cpl",
    ".dll",
    ".sys",
    ".lnk",
    ".inf",
    ".jar",
    ".sh",
    ".app",
    ".deb",
    ".rpm",
    ".drv",
}

_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *{f"COM{i}" for i in range(1, 10)},
    *{f"LPT{i}" for i in range(1, 10)},
}

_ILLEGAL_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class FileValidationError(Exception):
    """Raised when an uploaded file fails filename, extension, or header validation."""

    def __init__(self, code: str, message: str, status_code: int = 415) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class SecurityError(Exception):
    """Raised on path traversal or security boundary violation."""


def sanitize_filename(raw_name: str | None) -> str:
    """Normalize and sanitize a client-supplied filename for safe Windows storage."""
    if not raw_name:
        return "unnamed_file"

    name = unicodedata.normalize("NFC", raw_name)
    # Strip any Unix or Windows directory components
    name = name.replace("\\", "/").split("/")[-1]
    # Remove control characters and Windows-forbidden characters
    name = _ILLEGAL_CHARS_RE.sub("_", name)
    name = name.strip(" .")

    if not name or name in {".", ".."}:
        return "unnamed_file"

    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem = name
        ext = ""
    else:
        ext = f".{ext}"

    stem = stem.strip(" .") or "unnamed_file"
    if stem.upper() in _WINDOWS_RESERVED:
        stem = f"file_{stem}"

    max_stem_len = max(16, 180 - len(ext))
    if len(stem) > max_stem_len:
        stem = stem[:max_stem_len].rstrip(" .")

    return f"{stem}{ext}"


def classify_extension(filename: str) -> tuple[str, str]:
    """Validate file extension and return (category, lower_extension)."""
    ext = Path(filename).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        raise FileValidationError(
            "BLOCKED_FILE_TYPE",
            f"File type '{ext}' is blocked for security reasons.",
            status_code=415,
        )

    for category, extensions in CATEGORY_EXTENSIONS.items():
        if ext in extensions:
            return category, ext

    if not ext:
        raise FileValidationError(
            "UNSUPPORTED_FILE_TYPE",
            "Files without an extension are not supported.",
            status_code=415,
        )

    raise FileValidationError(
        "UNSUPPORTED_FILE_TYPE",
        f"File extension '{ext}' is not in the supported allowlist.",
        status_code=415,
    )


def validate_file_header(header_bytes: bytes, extension: str) -> None:
    """Reject disguised executables/scripts even if renamed with an allowed extension."""
    if not header_bytes:
        return

    # Windows PE executable (MZ)
    if header_bytes.startswith(b"MZ"):
        raise FileValidationError(
            "DISGUISED_EXECUTABLE",
            "File content matches a Windows executable and was rejected.",
            status_code=415,
        )
    # ELF binary
    if header_bytes.startswith(b"\x7fELF"):
        raise FileValidationError(
            "DISGUISED_EXECUTABLE",
            "File content matches an ELF binary and was rejected.",
            status_code=415,
        )
    # Mach-O binaries
    if header_bytes[:4] in {
        b"\xfe\xed\xfa\xce",
        b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xcf\xfa\xed\xfe",
        b"\xca\xfe\xba\xbe",
    }:
        raise FileValidationError(
            "DISGUISED_EXECUTABLE",
            "File content matches a Mach-O binary and was rejected.",
            status_code=415,
        )
    # Windows .lnk shortcut header
    if header_bytes.startswith(b"\x4c\x00\x00\x00\x01\x14\x02\x00"):
        raise FileValidationError(
            "DISGUISED_EXECUTABLE",
            "File content matches a Windows shortcut (.lnk) and was rejected.",
            status_code=415,
        )
    # Disguised JPEG/PNG check only if clearly an executable script shebang
    if extension in CATEGORY_EXTENSIONS["photos"] | CATEGORY_EXTENSIONS["videos"]:
        if header_bytes.lstrip().startswith(b"#!"):
            raise FileValidationError(
                "DISGUISED_EXECUTABLE",
                "Script content cannot be uploaded as media.",
                status_code=415,
            )


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    """Resolve target_path and verify it stays strictly within base_dir."""
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    if not resolved_target.is_relative_to(resolved_base):
        raise SecurityError(f"Path traversal attempt blocked: {target_path}")
    return resolved_target
