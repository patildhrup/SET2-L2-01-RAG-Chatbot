"""Streaming upload storage with size enforcement and content hashing."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.exceptions import PayloadTooLargeError
from app.services.ingestion.errors import (
    DocumentStorageError,
    EmptyDocumentError,
    InvalidDocumentError,
    UnsupportedDocumentError,
)
from app.services.ingestion.validation import SUPPORTED_EXTENSIONS

_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


@dataclass(frozen=True)
class StoredFile:
    path: Path
    size_bytes: int
    sha256: str
    extension: str


class DocumentStorage:
    """Stores files under an injected root using generated identifiers.

    The original filename is never used as a path component; it is stored in
    the database for display only.
    """

    _READ_CHUNK_SIZE = 1024 * 1024

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def save(
        self,
        source: BinaryIO,
        *,
        owner_key: str,
        knowledge_base_id: str,
        document_id: str,
        extension: str,
        max_bytes: int,
    ) -> StoredFile:
        target = self._target(
            owner_key=owner_key,
            knowledge_base_id=knowledge_base_id,
            document_id=document_id,
            extension=extension,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_path = target.with_name(target.name + ".part")

        digest = hashlib.sha256()
        total = 0
        try:
            with temp_path.open("wb") as handle:
                while True:
                    chunk = source.read(self._READ_CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise PayloadTooLargeError(
                            f"Files larger than {max_bytes} bytes are not allowed."
                        )
                    digest.update(chunk)
                    handle.write(chunk)

            if total == 0:
                raise EmptyDocumentError("The uploaded file is empty.")

            os.replace(temp_path, target)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise

        return StoredFile(
            path=target,
            size_bytes=total,
            sha256=digest.hexdigest(),
            extension=extension,
        )

    def existing_path(self, value: str | Path) -> Path:
        """Resolve a stored path and refuse anything outside the upload root."""
        path = Path(value).resolve()
        if path != self._root and self._root not in path.parents:
            raise DocumentStorageError("Stored file is outside the upload directory.")
        if not path.is_file():
            raise DocumentStorageError("Stored file is missing.")
        return path

    def delete(self, path: Path) -> None:
        resolved = Path(path).resolve()
        if resolved != self._root and self._root not in resolved.parents:
            raise ValueError("Refusing to delete outside the upload root.")
        resolved.unlink(missing_ok=True)

    def _target(
        self,
        *,
        owner_key: str,
        knowledge_base_id: str,
        document_id: str,
        extension: str,
    ) -> Path:
        for component in (owner_key, knowledge_base_id, document_id):
            if not _SAFE_COMPONENT.fullmatch(component):
                raise InvalidDocumentError("Invalid storage identifier.")
        if extension not in SUPPORTED_EXTENSIONS:
            raise UnsupportedDocumentError(
                "Only PDF and TXT files are supported."
            )

        target = (
            self._root / owner_key / knowledge_base_id / f"{document_id}{extension}"
        ).resolve()
        if self._root not in target.parents:
            raise InvalidDocumentError("Invalid storage path.")
        return target
