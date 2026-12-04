"""PDF and TXT text extraction with page-aware results."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from app.services.ingestion.cleaning import clean_text
from app.services.ingestion.errors import (
    DocumentExtractionError,
    EmptyDocumentError,
    EncryptedDocumentError,
    InvalidDocumentError,
    UnsupportedDocumentError,
)


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int | None
    text: str


@dataclass(frozen=True)
class ExtractedDocument:
    pages: tuple[ExtractedPage, ...]
    page_count: int


class TextExtractor:
    def extract(self, path: Path, extension: str) -> ExtractedDocument:
        if extension == ".pdf":
            return self._extract_pdf(path)
        if extension == ".txt":
            return self._extract_txt(path)
        raise UnsupportedDocumentError("Only PDF and TXT files are supported.")

    def _extract_pdf(self, path: Path) -> ExtractedDocument:
        try:
            reader = PdfReader(path, strict=False)
        except Exception as exc:
            raise DocumentExtractionError(
                "The PDF could not be parsed."
            ) from exc

        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
            except Exception as exc:
                raise EncryptedDocumentError(
                    "Encrypted PDFs are not supported."
                ) from exc
            if not decrypted or reader.is_encrypted:
                raise EncryptedDocumentError("Encrypted PDFs are not supported.")

        try:
            page_count = len(reader.pages)
        except Exception as exc:
            raise DocumentExtractionError(
                "The PDF page tree could not be read."
            ) from exc

        pages: list[ExtractedPage] = []
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                raw_text = page.extract_text() or ""
            except Exception as exc:
                raise DocumentExtractionError(
                    f"Text could not be extracted from page {page_number}."
                ) from exc

            text = clean_text(raw_text)
            if text:
                pages.append(ExtractedPage(page_number=page_number, text=text))

        if not pages:
            raise EmptyDocumentError("The PDF contains no extractable text.")

        return ExtractedDocument(pages=tuple(pages), page_count=page_count)

    def _extract_txt(self, path: Path) -> ExtractedDocument:
        try:
            raw_text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidDocumentError(
                "TXT files must be valid UTF-8 text."
            ) from exc
        except OSError as exc:
            raise DocumentExtractionError(
                "The TXT file could not be read."
            ) from exc

        text = clean_text(raw_text)
        if not text:
            raise EmptyDocumentError("The TXT file contains no text.")

        return ExtractedDocument(
            pages=(ExtractedPage(page_number=None, text=text),),
            page_count=1,
        )
