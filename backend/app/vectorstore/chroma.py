"""Chroma client and per-knowledge-base collection factory.

Isolation model: one physical Chroma collection per knowledge base, named from
both the owner and the knowledge-base id. Deletion is therefore a single
operation and a missing metadata filter cannot leak another tenant's chunks.
The trade-off is that cross-collection search requires fan-out; add that only
if the product needs it.
"""

from __future__ import annotations

import re
from pathlib import Path

import chromadb
from chromadb.api import ClientAPI
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings


def create_chroma_client(path: Path) -> ClientAPI:
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(path),
        settings=ChromaSettings(
            anonymized_telemetry=False,
            allow_reset=False,
        ),
    )


def vector_collection_name(knowledge_base_id: str, owner_id: str | None = None) -> str:
    """Build a Chroma-safe collection name.

    ChromaDB collection names allow alphanumeric, hyphen, underscore.
    Must be 3-63 chars, start/end with alphanumeric.
    """
    # legacy call style: vector_collection_name(owner_id=..., knowledge_base_id=...)
    if owner_id is None:
        # could be called positionally as (knowledge_base_id)
        kb = re.sub(r"[^a-zA-Z0-9_-]", "", str(knowledge_base_id))
        return f"kb_{kb}"[:63]
    owner = re.sub(r"[^a-zA-Z0-9_-]", "", str(owner_id))
    kb = re.sub(r"[^a-zA-Z0-9]", "", str(knowledge_base_id))
    return f"kb_{owner}_{kb}"[:63]


class ChromaVectorStoreFactory:
    """Creates LangChain ``Chroma`` handles for a given collection."""

    def __init__(self, client: ClientAPI, embeddings: Embeddings) -> None:
        self._client = client
        self._embeddings = embeddings

    @property
    def embeddings(self) -> Embeddings:
        """Expose the embedder so retrieval can use the same query embedding."""
        return self._embeddings

    def prepare_embeddings(self) -> None:
        """Load the embedding model before metadata is built.

        ``EmbeddingService`` exposes the resolved model revision only after the
        model is loaded. Loading here lets ingestion record the actual model
        identity instead of the pre-load configuration. Implementations that
        have no ``load`` method (including test fakes) are a no-op.
        """
        load = getattr(self._embeddings, "load", None)
        if callable(load):
            load()

    @property
    def embedding_model_info(self) -> object | None:
        """Return the embedder's model info when it exposes one."""
        return getattr(self._embeddings, "model_info", None)

    def for_collection(self, collection_name: str, *, create: bool = True) -> Chroma:
        """Return a handle; pass ``create=False`` on read paths.

        Read paths must not silently create an empty collection when a
        knowledge base has no vectors yet.
        """
        return Chroma(
            client=self._client,
            collection_name=collection_name,
            embedding_function=self._embeddings,
            create_collection_if_not_exists=create,
        )

    def delete_collection(self, collection_name: str) -> None:
        try:
            self._client.delete_collection(collection_name)
        except (NotFoundError, ValueError):
            # Deleting an already-absent collection is idempotent.
            return

    def heartbeat(self) -> int:
        return self._client.heartbeat()
