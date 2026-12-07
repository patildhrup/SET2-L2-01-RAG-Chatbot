"""Firestore-backed repositories for application data.

These repositories store only metadata in Firestore. Embeddings/vectors remain
in ChromaDB. Ownership is enforced by filtering on user_id/owner_id derived from
the verified backend identity (never trusted from frontend input).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Sequence

from app.core.enums import ChatRole, DocumentStatus
from app.core.exceptions import ConflictError, NotFoundError
from app.db.firestore import FirestoreStore
from app.db.records import Record, as_record
from app.utils.ids import new_id


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_doc(data: dict[str, Any] | None) -> Record | None:
    return as_record(data)


class UserRepository:
    def __init__(self, store: FirestoreStore, collection: str = "users") -> None:
        self.store = store
        self.collection = collection

    def add(self, *, email: str, full_name: str | None, password_hash: str) -> dict[str, Any]:
        existing = self.find_by_email(email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")
        user_id = new_id()
        doc = {
            "id": user_id,
            "uid": user_id,
            "email": email,
            "display_name": full_name,
            "full_name": full_name,
            "password_hash": password_hash,
            "created_at": self.store.server_timestamp,
            "updated_at": self.store.server_timestamp,
        }
        saved = self.store.set_doc(self.collection, user_id, doc)
        return _normalize_doc(saved) or as_record(doc)

    def get(self, user_id: str) -> Record | None:
        return _normalize_doc(self.store.get_doc(self.collection, user_id))

    def find_by_email(self, email: str) -> Record | None:
        items = self.store.query_docs(self.collection, filters=[("email", "==", email)], limit=1)
        return _normalize_doc(items[0]) if items else None

    def update_profile(self, user: Record | dict[str, Any], *, full_name: str | None) -> Record:
        user_id = user["id"] if isinstance(user, dict) else user.id
        updated = self.store.update_doc(
            self.collection,
            user_id,
            {"display_name": full_name, "full_name": full_name, "updated_at": self.store.server_timestamp},
        )
        return _normalize_doc(updated) or as_record({"id": user_id, "full_name": full_name, "display_name": full_name})


class KnowledgeBaseRepository:
    def __init__(self, store: FirestoreStore, collection: str = "knowledge_bases") -> None:
        self.store = store
        self.collection = collection

    def add(self, *, owner_id: str, name: str, description: str | None, embedding_model: str, vector_collection: str, knowledge_base_id: str | None = None) -> Record:
        # uniqueness (owner_id + name) - best effort check then write
        existing = self.store.query_docs(self.collection, filters=[("owner_id", "==", owner_id), ("name", "==", name.strip())], limit=1)
        if existing:
            raise ConflictError("A knowledge base with this name already exists.")
        kb_id = knowledge_base_id or new_id()
        doc = {
            "id": kb_id,
            "owner_id": owner_id,
            "name": name.strip(),
            "description": description,
            "embedding_model": embedding_model,
            "vector_collection": vector_collection,
            "created_at": self.store.server_timestamp,
            "updated_at": self.store.server_timestamp,
        }
        return _normalize_doc(self.store.set_doc(self.collection, kb_id, doc)) or as_record(doc)

    def get(self, knowledge_base_id: str, *, owner_id: str) -> Record | None:
        doc = _normalize_doc(self.store.get_doc(self.collection, knowledge_base_id))
        if doc is None or doc.owner_id != owner_id:
            return None
        return doc

    def list(self, *, owner_id: str, limit: int = 50, offset: int = 0) -> Sequence[Record]:
        page = self.store.list_docs(
            self.collection,
            filters=[("owner_id", "==", owner_id)],
            order_by="created_at",
            direction="desc",
            limit=limit,
            offset=offset,
        )
        return [r for r in (_normalize_doc(item) for item in page.items) if r is not None]

    def count(self, *, owner_id: str) -> int:
        page = self.store.list_docs(self.collection, filters=[("owner_id", "==", owner_id)], limit=1, offset=0)
        return page.total

    def delete(self, knowledge_base_id: str, *, owner_id: str) -> bool:
        doc = self.get(knowledge_base_id, owner_id=owner_id)
        if doc is None:
            return False
        self.store.delete_doc(self.collection, knowledge_base_id)
        return True


class DocumentRepository:
    def __init__(self, store: FirestoreStore, collection: str = "documents") -> None:
        self.store = store
        self.collection = collection

    def add(self, *, document_id: str, knowledge_base_id: str, owner_id: str, filename: str, content_type: str | None, size_bytes: int, sha256: str, storage_path: str) -> Record:
        doc = {
            "id": document_id,
            "document_id": document_id,
            "knowledge_base_id": knowledge_base_id,
            "user_id": owner_id,
            "owner_id": owner_id,
            "filename": filename,
            "file_type": content_type,
            "content_type": content_type,
            "file_size": size_bytes,
            "size_bytes": size_bytes,
            "file_hash": sha256,
            "sha256": sha256,
            "storage_path": storage_path,
            "status": DocumentStatus.UPLOADED.value,
            "processing_status": DocumentStatus.UPLOADED.value,
            "error_message": None,
            "total_chunks": 0,
            "chunk_count": 0,
            "created_at": self.store.server_timestamp,
            "updated_at": self.store.server_timestamp,
        }
        return _normalize_doc(self.store.set_doc(self.collection, document_id, doc)) or as_record(doc)

    def find_by_hash(self, *, knowledge_base_id: str, sha256: str) -> Record | None:
        items = self.store.query_docs(
            self.collection,
            filters=[("knowledge_base_id", "==", knowledge_base_id), ("sha256", "==", sha256)],
            limit=1,
        )
        return _normalize_doc(items[0]) if items else None

    def get_for_owner(self, document_id: str, *, knowledge_base_id: str, owner_id: str) -> Record | None:
        doc = _normalize_doc(self.store.get_doc(self.collection, document_id))
        if not doc:
            return None
        if doc.knowledge_base_id != knowledge_base_id:
            return None
        if getattr(doc, 'owner_id', None) != owner_id and getattr(doc, 'user_id', None) != owner_id:
            return None
        return doc

    def get_for_processing(self, document_id: str, *, owner_id: str) -> Record | None:
        doc = _normalize_doc(self.store.get_doc(self.collection, document_id))
        if not doc:
            return None
        if getattr(doc, 'owner_id', None) != owner_id and getattr(doc, 'user_id', None) != owner_id:
            return None
        return doc

    def list_for_owner(self, *, knowledge_base_id: str, owner_id: str, limit: int = 50, offset: int = 0) -> Sequence[Record]:
        page = self.store.list_docs(
            self.collection,
            filters=[("knowledge_base_id", "==", knowledge_base_id), ("owner_id", "==", owner_id)],
            order_by="created_at",
            direction="desc",
            limit=limit,
            offset=offset,
        )
        return [r for r in (_normalize_doc(item) for item in page.items) if r is not None]

    def count_for_owner(self, *, knowledge_base_id: str, owner_id: str) -> int:
        page = self.store.list_docs(self.collection, filters=[("knowledge_base_id", "==", knowledge_base_id), ("owner_id", "==", owner_id)], limit=1, offset=0)
        return page.total

    def count_by_status(self, *, knowledge_base_id: str, owner_id: str) -> dict[DocumentStatus, int]:
        # simple approach: query by status; avoids composite aggregation dependency
        counts: dict[DocumentStatus, int] = {}
        for status in DocumentStatus:
            page = self.store.list_docs(
                self.collection,
                filters=[("knowledge_base_id", "==", knowledge_base_id), ("owner_id", "==", owner_id), ("status", "==", status.value)],
                limit=1,
                offset=0,
            )
            if page.total:
                counts[status] = page.total
        return counts

    def delete(self, document: Record | dict[str, Any]) -> None:
        doc_id = document["id"] if isinstance(document, dict) else document.id
        self.store.delete_doc(self.collection, doc_id)

    def update_status(self, document: Record | dict[str, Any], status: DocumentStatus, *, error_message: str | None = None, chunk_count: int | None = None) -> None:
        doc_id = document["id"] if isinstance(document, dict) else document.id
        updates: dict[str, Any] = {
            "status": status.value,
            "processing_status": status.value,
            "error_message": error_message,
            "updated_at": self.store.server_timestamp,
        }
        if chunk_count is not None:
            updates["chunk_count"] = chunk_count
            updates["total_chunks"] = chunk_count
        self.store.update_doc(self.collection, doc_id, updates)
        if isinstance(document, dict):
            document.update(updates)
        else:
            for k, v in updates.items():
                setattr(document, k, v)


class ChatSessionRepository:
    def __init__(self, store: FirestoreStore, collection: str = "conversations") -> None:
        self.store = store
        self.collection = collection

    def add(self, *, owner_id: str, knowledge_base_id: str, title: str | None) -> Record:
        sid = new_id()
        doc = {
            "id": sid,
            "conversation_id": sid,
            "owner_id": owner_id,
            "user_id": owner_id,
            "knowledge_base_id": knowledge_base_id,
            "title": title,
            "created_at": self.store.server_timestamp,
            "updated_at": self.store.server_timestamp,
        }
        return _normalize_doc(self.store.set_doc(self.collection, sid, doc)) or as_record(doc)

    def get(self, session_id: str, *, owner_id: str) -> Record | None:
        doc = _normalize_doc(self.store.get_doc(self.collection, session_id))
        if not doc or doc.owner_id != owner_id:
            return None
        return doc

    def list(self, *, owner_id: str, knowledge_base_id: str | None = None, limit: int = 50, offset: int = 0) -> Sequence[Record]:
        filters: list[tuple[str, str, Any]] = [("owner_id", "==", owner_id)]
        if knowledge_base_id is not None:
            filters.append(("knowledge_base_id", "==", knowledge_base_id))
        page = self.store.list_docs(self.collection, filters=filters, order_by="updated_at", direction="desc", limit=limit, offset=offset)
        return [r for r in (_normalize_doc(item) for item in page.items) if r is not None]

    def count(self, *, owner_id: str, knowledge_base_id: str | None = None) -> int:
        filters: list[tuple[str, str, Any]] = [("owner_id", "==", owner_id)]
        if knowledge_base_id is not None:
            filters.append(("knowledge_base_id", "==", knowledge_base_id))
        return self.store.list_docs(self.collection, filters=filters, limit=1, offset=0).total

    def update_title(self, chat_session: Record | dict[str, Any], title: str) -> None:
        sid = chat_session["id"] if isinstance(chat_session, dict) else chat_session.id
        updated = self.store.update_doc(self.collection, sid, {"title": title, "updated_at": self.store.server_timestamp})
        if isinstance(chat_session, dict): chat_session.update(updated)
        else:
            for k,v in (updated.data.items() if isinstance(updated, Record) else updated.items()):
                if k != 'id': setattr(chat_session, k, v)

    def touch(self, chat_session: Record | dict[str, Any]) -> None:
        sid = chat_session["id"] if isinstance(chat_session, dict) else chat_session.id
        updated = self.store.update_doc(self.collection, sid, {"updated_at": self.store.server_timestamp})
        if isinstance(chat_session, dict): chat_session.update(updated)
        else:
            for k,v in (updated.data.items() if isinstance(updated, Record) else updated.items()):
                if k != 'id': setattr(chat_session, k, v)

    def delete(self, chat_session: Record | dict[str, Any]) -> None:
        sid = chat_session["id"] if isinstance(chat_session, dict) else chat_session.id
        self.store.delete_doc(self.collection, sid)


class ChatMessageRepository:
    def __init__(self, store: FirestoreStore, collection: str = "messages") -> None:
        self.store = store
        self.collection = collection

    def add(self, *, session_id: str, owner_id: str, role: ChatRole, content: str, citations: list[dict] | None = None) -> Record:
        mid = new_id()
        doc = {
            "id": mid,
            "message_id": mid,
            "session_id": session_id,
            "conversation_id": session_id,
            "user_id": owner_id,
            "owner_id": owner_id,
            "role": role.value if hasattr(role, "value") else str(role),
            "content": content,
            "sources": citations,
            "citations": citations,
            "created_at": self.store.server_timestamp,
        }
        return _normalize_doc(self.store.set_doc(self.collection, mid, doc)) or as_record(doc)

    def list_for_session(self, session_id: str, *, owner_id: str, limit: int = 200) -> Sequence[Record]:
        items = self.store.query_docs(
            self.collection,
            filters=[("session_id", "==", session_id), ("owner_id", "==", owner_id)],
            order_by="created_at",
            direction="asc",
            limit=limit,
        )
        return [r for r in (_normalize_doc(item) for item in items) if r is not None]
