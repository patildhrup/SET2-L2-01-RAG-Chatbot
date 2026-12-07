"""Firestore service layer.

Repositories/services use this module instead of touching firebase_admin
directly. It provides:
- server timestamps
- consistent error mapping
- pagination helpers
- small transaction helper
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

try:
    from google.api_core import exceptions as gexc
    from google.cloud.firestore_v1 import SERVER_TIMESTAMP as _FS_SERVER_TIMESTAMP, Client
    from app.core.constants import SERVER_TIMESTAMP
except Exception:  # pragma: no cover - allows unit tests without firestore libs
    gexc = None
    from app.core.constants import SERVER_TIMESTAMP
    Client = Any  # type: ignore

from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Page:
    items: list[dict[str, Any]]
    total: int
    limit: int
    offset: int


class FirestoreStore:
    """Thin, testable wrapper around a Firestore client."""

    def __init__(self, client: Client) -> None:
        self.client = client

    @property
    def server_timestamp(self):
        return SERVER_TIMESTAMP

    def collection(self, name: str):
        return self.client.collection(name)

    def _handle(self, exc: Exception, *, action: str) -> None:
        if gexc is not None:
            if isinstance(exc, gexc.NotFound):
                raise NotFoundError("Requested record was not found.") from exc
            if isinstance(exc, gexc.AlreadyExists):
                raise ConflictError("Record already exists.") from exc
            if isinstance(exc, (gexc.ServiceUnavailable, gexc.DeadlineExceeded, gexc.Aborted, gexc.Internal)):
                logger.error("Firestore unavailable", extra={"action": action}, exc_info=True)
                raise ServiceUnavailableError("Database is temporarily unavailable.") from exc
        # in-memory store raises its own NotFound
        if exc.__class__.__name__ == 'NotFound':
            raise NotFoundError("Requested record was not found.") from exc
        logger.exception("Firestore operation failed", extra={"action": action})
        raise ServiceUnavailableError("Database operation failed.") from exc

    def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        try:
            snap = self.collection(collection).document(doc_id).get()
        except Exception as exc:
            self._handle(exc, action=f"get:{collection}")
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        data.setdefault("id", snap.id)
        return data

    def set_doc(self, collection: str, doc_id: str, data: dict[str, Any], *, merge: bool = False) -> dict[str, Any]:
        try:
            ref = self.collection(collection).document(doc_id)
            ref.set(data, merge=merge)
            snap = ref.get()
        except Exception as exc:
            self._handle(exc, action=f"set:{collection}")
        result = snap.to_dict() or {}
        result.setdefault("id", snap.id)
        return result

    def update_doc(self, collection: str, doc_id: str, data: dict[str, Any]) -> dict[str, Any]:
        try:
            ref = self.collection(collection).document(doc_id)
            ref.update(data)
            snap = ref.get()
        except gexc.NotFound as exc:
            raise NotFoundError("Requested record was not found.") from exc
        except Exception as exc:
            self._handle(exc, action=f"update:{collection}")
        result = snap.to_dict() or {}
        result.setdefault("id", snap.id)
        return result

    def delete_doc(self, collection: str, doc_id: str) -> None:
        try:
            self.collection(collection).document(doc_id).delete()
        except Exception as exc:
            self._handle(exc, action=f"delete:{collection}")

    def list_docs(
        self,
        collection: str,
        *,
        filters: Sequence[tuple[str, str, Any]] = (),
        order_by: str | None = None,
        direction: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> Page:
        try:
            query = self.collection(collection)
            for field, op, value in filters:
                query = query.where(field, op, value)
            if order_by:
                try:
                    from google.cloud.firestore_v1 import Query as GQuery
                    dir_enum = GQuery.DESCENDING if direction == "desc" else GQuery.ASCENDING
                except Exception:
                    dir_enum = direction
                query = query.order_by(order_by, direction=dir_enum)
            # total count (kept simple; acceptable for this app scale)
            count_query = query.count()
            total = int(count_query.get()[0][0].value)
            docs = list(query.offset(max(0, offset)).limit(max(1, limit)).stream())
        except Exception as exc:
            self._handle(exc, action=f"list:{collection}")

        items: list[dict[str, Any]] = []
        for snap in docs:
            data = snap.to_dict() or {}
            data.setdefault("id", snap.id)
            items.append(data)
        return Page(items=items, total=total, limit=limit, offset=offset)

    def query_docs(
        self,
        collection: str,
        *,
        filters: Sequence[tuple[str, str, Any]] = (),
        order_by: str | None = None,
        direction: str = "desc",
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        try:
            query = self.collection(collection)
            for field, op, value in filters:
                query = query.where(field, op, value)
            if order_by:
                # Handle both real Firestore and in-memory (which accepts string direction)
                try:
                    from google.cloud.firestore_v1 import Query as GQuery
                    dir_enum = GQuery.DESCENDING if direction == "desc" else GQuery.ASCENDING
                except Exception:
                    dir_enum = direction
                query = query.order_by(order_by, direction=dir_enum)
            if limit is not None:
                query = query.limit(limit)
            docs = list(query.stream())
        except Exception as exc:
            self._handle(exc, action=f"query:{collection}")
        items: list[dict[str, Any]] = []
        for snap in docs:
            data = snap.to_dict() or {}
            data.setdefault("id", snap.id)
            items.append(data)
        return items

    def delete_many(self, collection: str, *, filters: Sequence[tuple[str, str, Any]] = (), batch_size: int = 200) -> int:
        """Delete matching docs in batches. Returns count deleted."""
        deleted = 0
        try:
            while True:
                query = self.collection(collection)
                for field, op, value in filters:
                    query = query.where(field, op, value)
                docs = list(query.limit(batch_size).stream())
                if not docs:
                    break
                batch = self.client.batch()
                for snap in docs:
                    batch.delete(snap.reference)
                    deleted += 1
                batch.commit()
                if len(docs) < batch_size:
                    break
        except Exception as exc:
            self._handle(exc, action=f"delete_many:{collection}")
        return deleted
