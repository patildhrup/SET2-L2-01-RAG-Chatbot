"""Configurable, page-aware text chunking."""

from __future__ import annotations

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.services.ingestion.errors import EmptyDocumentError
from app.services.ingestion.extraction import ExtractedDocument


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    chunk_index: int
    page_number: int | None
    text: str


class TextChunker:
    def __init__(self, *, chunk_size: int = 1000, chunk_overlap: int = 150) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if chunk_overlap < 0:
            raise ValueError("chunk_overlap must not be negative")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
            keep_separator=True,
        )

    def chunk(
        self, extracted: ExtractedDocument, *, document_id: str
    ) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []
        for page in extracted.pages:
            for piece in self._splitter.split_text(page.text):
                text = piece.strip()
                if not text:
                    continue
                index = len(chunks)
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{document_id}:{index}",
                        chunk_index=index,
                        page_number=page.page_number,
                        text=text,
                    )
                )

        if not chunks:
            raise EmptyDocumentError("The document contains no chunkable text.")
        return chunks
