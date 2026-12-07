"""Upload storage with size enforcement and content hashing.

Supports local filesystem storage (default) and Supabase Storage (files only).
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

import requests

from app.core.exceptions import PayloadTooLargeError, ServiceUnavailableError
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
    path: str  # storage reference persisted in DB (local path or sb://bucket/object)
    local_path: str  # local filesystem path for validation/processing
    size_bytes: int
    sha256: str
    extension: str
    storage_backend: str = "local"


def _safe_component(value: str) -> str:
    if not _SAFE_COMPONENT.fullmatch(value):
        raise InvalidDocumentError("Invalid storage identifier.")
    return value


def _storage_object_name(*, owner_key: str, knowledge_base_id: str, document_id: str, extension: str) -> str:
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedDocumentError("Only PDF and TXT files are supported.")
    return "/".join(
        [
            _safe_component(owner_key),
            _safe_component(knowledge_base_id),
            f"{_safe_component(document_id)}{extension}",
        ]
    )


class DocumentStorage(Protocol):
    def save(
        self,
        source: BinaryIO,
        *,
        owner_key: str,
        knowledge_base_id: str,
        document_id: str,
        extension: str,
        max_bytes: int,
    ) -> StoredFile: ...

    def local_path(self, value: str, *, document_id: str) -> Path: ...

    def delete(self, value: str) -> None: ...


class LocalDocumentStorage:
    """Stores files under an injected root using generated identifiers."""

    _READ_CHUNK_SIZE = 1024 * 1024

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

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
        rel = _storage_object_name(
            owner_key=owner_key,
            knowledge_base_id=knowledge_base_id,
            document_id=document_id,
            extension=extension,
        )
        target = (self._root / rel).resolve()
        if self._root not in target.parents:
            raise InvalidDocumentError("Invalid storage path.")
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
                        raise PayloadTooLargeError(f"Files larger than {max_bytes} bytes are not allowed.")
                    digest.update(chunk)
                    handle.write(chunk)
            if total == 0:
                raise EmptyDocumentError("The uploaded file is empty.")
            os.replace(temp_path, target)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise

        return StoredFile(
            path=str(target),
            local_path=str(target),
            size_bytes=total,
            sha256=digest.hexdigest(),
            extension=extension,
            storage_backend="local",
        )

    def local_path(self, value: str, *, document_id: str) -> Path:
        del document_id
        path = Path(value).resolve()
        if path != self._root and self._root not in path.parents:
            raise DocumentStorageError("Stored file is outside the upload directory.")
        if not path.is_file():
            raise DocumentStorageError("Stored file is missing.")
        return path

    def delete(self, value: str) -> None:
        resolved = Path(value).resolve()
        if resolved != self._root and self._root not in resolved.parents:
            raise ValueError("Refusing to delete outside the upload root.")
        resolved.unlink(missing_ok=True)


class SupabaseDocumentStorage:
    """Stores files in Supabase Storage (bucket/object path).

    Files are downloaded to a local temp path for ingestion/processing.
    """

    _READ_CHUNK_SIZE = 1024 * 1024

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        bucket: str,
        cache_root: Path,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._bucket = bucket.strip()
        self._cache_root = cache_root.resolve()
        self._cache_root.mkdir(parents=True, exist_ok=True)
        if not self._base_url or not self._api_key or not self._bucket:
            raise ServiceUnavailableError("Supabase storage is not configured on this server.")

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
        object_name = _storage_object_name(
            owner_key=owner_key,
            knowledge_base_id=knowledge_base_id,
            document_id=document_id,
            extension=extension,
        )
        local_target = (self._cache_root / object_name).resolve()
        if self._cache_root not in local_target.parents:
            raise InvalidDocumentError("Invalid storage path.")
        local_target.parent.mkdir(parents=True, exist_ok=True)
        temp_path = local_target.with_name(local_target.name + ".part")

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
                        raise PayloadTooLargeError(f"Files larger than {max_bytes} bytes are not allowed.")
                    digest.update(chunk)
                    handle.write(chunk)
            if total == 0:
                raise EmptyDocumentError("The uploaded file is empty.")
            self._upload_object(object_name=object_name, source_path=temp_path)
            os.replace(temp_path, local_target)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise

        return StoredFile(
            path=f"sb://{self._bucket}/{object_name}",
            local_path=str(local_target),
            size_bytes=total,
            sha256=digest.hexdigest(),
            extension=extension,
            storage_backend="supabase",
        )

    def local_path(self, value: str, *, document_id: str) -> Path:
        bucket, object_name = self._parse_ref(value)
        target = (self._cache_root / object_name).resolve()
        if self._cache_root not in target.parents:
            raise DocumentStorageError("Invalid storage path.")
        if target.is_file():
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        self._download_object(bucket=bucket, object_name=object_name, target=target)
        return target

    def delete(self, value: str) -> None:
        bucket, object_name = self._parse_ref(value)
        # remove remote object
        url = f"{self._base_url}/storage/v1/object/{bucket}/{object_name.lstrip('/')}"
        try:
            response = requests.delete(url, headers=self._headers(), timeout=20)
            if response.status_code not in {200, 204, 404}:
                raise DocumentStorageError(f"Supabase storage delete failed ({response.status_code}).")
        except requests.RequestException as exc:
            raise DocumentStorageError("Could not delete file from Supabase storage.") from exc

        # remove local cache if present
        local = (self._cache_root / object_name).resolve()
        if self._cache_root in local.parents and local.exists():
            local.unlink(missing_ok=True)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "apikey": self._api_key,
        }

    def _upload_object(self, *, object_name: str, source_path: Path) -> None:
        url = f"{self._base_url}/storage/v1/object/{self._bucket}/{object_name.lstrip('/')}"
        headers = {**self._headers(), "x-upsert": "false"}
        try:
            with source_path.open("rb") as handle:
                response = requests.post(url, headers=headers, data=handle, timeout=60)
        except requests.RequestException as exc:
            raise DocumentStorageError("Could not upload file to Supabase storage.") from exc
        if response.status_code not in {200, 201}:
            detail = response.text[:300]
            raise DocumentStorageError(f"Supabase storage upload failed ({response.status_code}): {detail}")

    def _download_object(self, *, bucket: str, object_name: str, target: Path) -> None:
        url = f"{self._base_url}/storage/v1/object/{bucket}/{object_name.lstrip('/')}"
        try:
            response = requests.get(url, headers=self._headers(), timeout=60, stream=True)
        except requests.RequestException as exc:
            raise DocumentStorageError("Could not download file from Supabase storage.") from exc
        if response.status_code == 404:
            raise DocumentStorageError("Stored file is missing in Supabase storage.")
        if response.status_code != 200:
            raise DocumentStorageError(f"Supabase storage download failed ({response.status_code}).")
        temp = target.with_name(target.name + ".part")
        try:
            with temp.open("wb") as handle:
                shutil.copyfileobj(response.raw, handle)
            os.replace(temp, target)
        except Exception:
            temp.unlink(missing_ok=True)
            raise

    def _parse_ref(self, value: str) -> tuple[str, str]:
        raw = (value or "").strip()
        prefix = "sb://"
        if not raw.startswith(prefix):
            # allow raw object path for same configured bucket
            return self._bucket, raw.lstrip("/")
        rest = raw[len(prefix):]
        bucket, _, object_name = rest.partition("/")
        if not bucket or not object_name:
            raise DocumentStorageError("Invalid Supabase storage reference.")
        return bucket, object_name.lstrip("/")
