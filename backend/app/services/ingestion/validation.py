"""Upload validation: filename, MIME type, size, and actual content.

The declared MIME type is advisory; content sniffing is authoritative. PDF
parsing (page tree, encryption) is intentionally left to extraction so the
upload request stays fast.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.core.exceptions import PayloadTooLargeError
from app.services.ingestion.errors import (
    EmptyDocumentError,
    InvalidDocumentError,
    UnsupportedDocumentError,
)

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".txt"})

_EXPECTED_MIME = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
}

_ALLOWED_MIME = {
    ".pdf": frozenset(
        {"application/pdf", "application/x-pdf", "application/octet-stream"}
    ),
    ".txt": frozenset(
        {"text/plain", "text/x-text", "application/octet-stream"}
    ),
}

_MAX_CONTROL_CHAR_RATIO = 0.01


class ValidatedUpload(BaseModel):
    model_config = ConfigDict(frozen=True)

    filename: str
    extension: str
    content_type: str
    declared_size: int | None = None


def _normalize_content_type(value: str | None) -> str | None:
    if not value:
        return None
    return value.split(";", 1)[0].strip().lower() or None


class UploadValidator:
    def __init__(self, *, max_bytes: int, max_filename_length: int = 255) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self.max_filename_length = max_filename_length

    def validate_metadata(
        self,
        *,
        filename: str | None,
        content_type: str | None,
        declared_size: int | None,
    ) -> ValidatedUpload:
        raw_filename = (filename or "").strip()
        if not raw_filename or "\x00" in raw_filename:
            raise InvalidDocumentError("A valid filename is required.")

        # Keep only the final component so path traversal cannot influence
        # storage. Storage paths are generated from IDs anyway.
        safe_filename = Path(raw_filename.replace("\\", "/")).name.strip()
        if not safe_filename or safe_filename in {".", ".."}:
            raise InvalidDocumentError("A valid filename is required.")
        if len(safe_filename) > self.max_filename_length:
            raise InvalidDocumentError("The filename is too long.")

        extension = Path(safe_filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise UnsupportedDocumentError(
                "Only PDF and TXT files are supported."
            )

        if declared_size is not None:
            if declared_size <= 0:
                raise EmptyDocumentError("The uploaded file is empty.")
            if declared_size > self.max_bytes:
                raise PayloadTooLargeError(
                    f"Files larger than {self.max_bytes} bytes are not allowed."
                )

        normalized_mime = _normalize_content_type(content_type)
        if normalized_mime and normalized_mime not in _ALLOWED_MIME[extension]:
            raise UnsupportedDocumentError(
                f"Content type '{normalized_mime}' does not match {extension}."
            )

        effective_mime = (
            normalized_mime
            if normalized_mime
            and normalized_mime != "application/octet-stream"
            else _EXPECTED_MIME[extension]
        )

        return ValidatedUpload(
            filename=safe_filename,
            extension=extension,
            content_type=effective_mime,
            declared_size=declared_size,
        )

    def validate_content(self, path: Path, extension: str) -> None:
        path = Path(path)
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise InvalidDocumentError("The uploaded file could not be read.") from exc

        if size == 0:
            raise EmptyDocumentError("The uploaded file is empty.")
        if size > self.max_bytes:
            raise PayloadTooLargeError(
                f"Files larger than {self.max_bytes} bytes are not allowed."
            )

        if extension == ".pdf":
            self._validate_pdf_content(path)
        elif extension == ".txt":
            self._validate_txt_content(path)
        else:
            raise UnsupportedDocumentError(
                "Only PDF and TXT files are supported."
            )

    def _validate_pdf_content(self, path: Path) -> None:
        try:
            with path.open("rb") as handle:
                header = handle.read(1024)
        except OSError as exc:
            raise InvalidDocumentError("The uploaded file could not be read.") from exc

        if b"%PDF-" not in header:
            raise InvalidDocumentError("The file does not contain a valid PDF header.")

    def _validate_txt_content(self, path: Path) -> None:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise InvalidDocumentError("The uploaded file could not be read.") from exc

        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidDocumentError(
                "TXT files must be valid UTF-8 text."
            ) from exc

        if "\x00" in text:
            raise InvalidDocumentError("TXT files must not contain NUL bytes.")

        control_count = sum(
            1
            for char in text
            if unicodedata.category(char) == "Cc" and char not in "\n\r\t\f"
        )
        if control_count > max(1, int(len(text) * _MAX_CONTROL_CHAR_RATIO)):
            raise InvalidDocumentError(
                "The file contains too many binary control characters."
            )

        if not text.strip():
            raise EmptyDocumentError("The TXT file contains no text.")
