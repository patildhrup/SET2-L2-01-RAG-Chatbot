"""Domain errors raised by the ingestion pipeline.

They subclass ``AppError`` so the existing centralized handlers translate them
into the standard JSON envelope. Messages here are safe to expose.
"""

from __future__ import annotations

from app.core.exceptions import AppError, ConflictError


class IngestionError(AppError):
    status_code = 500
    code = "ingestion_error"
    expose = False


class InvalidDocumentError(AppError):
    status_code = 422
    code = "invalid_document"


class UnsupportedDocumentError(AppError):
    status_code = 415
    code = "unsupported_document"


class EmptyDocumentError(AppError):
    status_code = 422
    code = "empty_document"


class EncryptedDocumentError(AppError):
    status_code = 422
    code = "encrypted_document"


class DocumentExtractionError(AppError):
    status_code = 422
    code = "document_extraction_error"


class DuplicateDocumentError(ConflictError):
    code = "duplicate_document"


class DocumentStorageError(AppError):
    status_code = 500
    code = "document_storage_error"
    expose = False
