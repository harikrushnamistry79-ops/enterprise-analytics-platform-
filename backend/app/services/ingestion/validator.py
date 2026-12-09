from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, status

ALLOWED_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".csv": ("CSV", "text/csv"),
    ".xlsx": (
        "XLSX",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    ".json": ("JSON", "application/json"),
}

MAX_SINGLE_UPLOAD_BYTES = 200 * 1024 * 1024  # 200 MB per single HTTP upload


@dataclass
class ValidatedUpload:
    safe_filename: str
    file_format: str
    content_type: str
    size_bytes: int


def sanitize_filename(raw_name: str) -> str:
    """Strip directory traversal segments and unsafe characters."""
    base = Path(raw_name or "dataset.csv").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "dataset"


def validate_upload_bytes(
    raw_filename: str,
    content: bytes,
    max_bytes: int = MAX_SINGLE_UPLOAD_BYTES,
) -> ValidatedUpload:
    """Validate file extension, size limits, and binary magic bytes."""
    safe_name = sanitize_filename(raw_filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Allowed formats: .csv, .xlsx, .json",
        )

    size_bytes = len(content)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if size_bytes > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size ({size_bytes} bytes) exceeds limit ({max_bytes} bytes).",
        )

    file_format, content_type = ALLOWED_EXTENSIONS[ext]

    if ext == ".xlsx":
        # Office Open XML (.xlsx) must begin with ZIP PK signature
        if not content.startswith(b"PK\x03\x04"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid .xlsx file signature (expected Office Open XML container).",
            )
    else:
        # Text formats (CSV / JSON) must not contain NUL bytes and must decode cleanly
        sample = content[:8192]
        if b"\x00" in sample:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Binary NUL bytes detected in text file '{safe_name}'.",
            )
        try:
            sample.decode("utf-8-sig", errors="strict")
        except UnicodeDecodeError:
            try:
                sample.decode("latin-1", errors="strict")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Unable to decode text file encoding.",
                ) from exc

    return ValidatedUpload(
        safe_filename=safe_name,
        file_format=file_format,
        content_type=content_type,
        size_bytes=size_bytes,
    )
