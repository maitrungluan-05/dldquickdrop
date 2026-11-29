"""Filename sanitization, extension policy, magic-byte checks, and path confinement."""

from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime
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

MIME_TO_EXTENSION: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/pjpeg": ".jpg",
    "image/png": ".png",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/heic-sequence": ".heic",
    "image/heif-sequence": ".heif",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/tiff": ".tif",
    "image/avif": ".avif",
    "image/x-adobe-dng": ".dng",
    "video/quicktime": ".mov",
    "video/mp4": ".mp4",
    "video/x-m4v": ".m4v",
    "video/webm": ".webm",
    "video/x-msvideo": ".avi",
    "video/x-matroska": ".mkv",
    "video/3gpp": ".3gp",
    "application/pdf": ".pdf",
    "application/zip": ".zip",
    "application/x-zip-compressed": ".zip",
    "application/x-rar-compressed": ".rar",
    "application/x-7z-compressed": ".7z",
    "application/gzip": ".gz",
    "application/json": ".json",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "text/markdown": ".md",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/wav": ".wav",
    "audio/aac": ".aac",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
}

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


def sniff_extension_from_header(header_bytes: bytes) -> str | None:
    """Infer file extension from magic bytes when client omits extension or sends octet-stream."""
    if not header_bytes:
        return None
    if header_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header_bytes.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if header_bytes.startswith(b"BM"):
        return ".bmp"
    if header_bytes.startswith((b"II*\x00", b"MM\x00*")):
        return ".tif"
    if len(header_bytes) >= 12 and header_bytes[:4] == b"RIFF":
        riff_type = header_bytes[8:12]
        if riff_type == b"WEBP":
            return ".webp"
        if riff_type == b"WAVE":
            return ".wav"
        if riff_type == b"AVI ":
            return ".avi"
    if len(header_bytes) >= 12 and header_bytes[4:8] == b"ftyp":
        brand = header_bytes[8:12]
        if brand in {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}:
            return ".heic"
        if brand in {b"avif", b"avis"}:
            return ".avif"
        if brand == b"qt  ":
            return ".mov"
        if brand == b"M4V ":
            return ".m4v"
        if brand == b"M4A ":
            return ".m4a"
        if brand.startswith((b"3gp", b"3g2")):
            return ".3gp"
        return ".mp4"
    if header_bytes.startswith(b"%PDF-"):
        return ".pdf"
    if header_bytes.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return ".zip"
    if header_bytes.startswith(b"Rar!\x1a\x07"):
        return ".rar"
    if header_bytes.startswith(b"7z\xbc\xaf\x27\x1c"):
        return ".7z"
    if header_bytes.startswith(b"\x1f\x8b"):
        return ".gz"
    if header_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        return ".mkv"
    if header_bytes.startswith(b"ID3"):
        return ".mp3"
    return None


def resolve_upload_file_meta(
    raw_filename: str | None,
    mime_type: str | None,
    header_bytes: bytes = b"",
) -> tuple[str, str, str]:
    """Resolve safe filename, category, and lowercase extension for an incoming iPhone/Web upload."""
    sanitized = sanitize_filename(raw_filename)
    if sanitized == "unnamed_file":
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized = f"quickdrop_{stamp}_{secrets.token_hex(3)}"

    ext = Path(sanitized).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        raise FileValidationError(
            "BLOCKED_FILE_TYPE",
            f"File type '{ext}' is blocked for security reasons.",
            status_code=415,
        )

    for category, extensions in CATEGORY_EXTENSIONS.items():
        if ext in extensions:
            return sanitized, category, ext

    cleaned_mime = (mime_type or "").split(";")[0].strip().lower()
    if not ext:
        inferred = ""
        if cleaned_mime and cleaned_mime != "application/octet-stream":
            inferred = MIME_TO_EXTENSION.get(cleaned_mime, "")
        if not inferred:
            inferred = sniff_extension_from_header(header_bytes) or ""
        if not inferred:
            inferred = ".txt" if cleaned_mime.startswith("text/") else ".bin"
        sanitized = sanitize_filename(f"{sanitized}{inferred}")
        ext = inferred
        for category, extensions in CATEGORY_EXTENSIONS.items():
            if ext in extensions:
                return sanitized, category, ext
        return sanitized, "files", ext

    # Preserve uncommon non-executable extensions as general files (magic-byte check still applies)
    return sanitized, "files", ext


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
