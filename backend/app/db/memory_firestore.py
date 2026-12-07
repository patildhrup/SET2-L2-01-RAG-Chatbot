"""In-memory Firestore-like store for tests/local dev without credentials.

Implements the small subset used by FirestoreStore/Repositories.
Not for production.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


class _Sentinel:
    def __init__(self, name: str): self.name = name
    def __repr__(self): return self.name

from app.core.constants import SERVER_TIMESTAMP, ServerTimestampSentinel


class NotFound(Exception):
    pass


@dataclass
class FakeSnapshot:
    id: str
    _data: dict[str, Any] | None
    reference: Any = None

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict[str, Any] | None:
        return deepcopy(self._data) if self._data is not None else None


class FakeDocumentRef:
    def __init__(self, client: 'InMemoryFirestoreClient', collection: str, doc_id: str):
        self.client = client
        self.collection = collection
        self.id = doc_id

    def get(self):
        data = self.client._data.get(self.collection, {}).get(self.id)
        return FakeSnapshot(id=self.id, _data=deepcopy(data) if data is not None else None, reference=self)

    def set(self, data: dict[str, Any], merge: bool = False):
        col = self.client._data.setdefault(self.collection, {})
        existing = col.get(self.id, {}) if merge else {}
        new = deepcopy(existing)
        for k, v in data.items():
            new[k] = self.client._resolve_value(v)
        col[self.id] = new

    def update(self, data: dict[str, Any]):
        col = self.client._data.setdefault(self.collection, {})
        if self.id not in col:
            raise NotFound('not found')
        for k, v in data.items():
            col[self.id][k] = self.client._resolve_value(v)

    def delete(self):
        self.client._data.get(self.collection, {}).pop(self.id, None)


class FakeQuery:
    def __init__(self, client: 'InMemoryFirestoreClient', collection: str):
        self.client = client
        self.collection = collection
        self._filters = []
        self._order_by = None
        self._direction = 'asc'
        self._limit = None
        self._offset = 0

    def where(self, field: str = None, op: str = None, value: Any = None, filter=None):
        # support both old (field,op,value) and newer filter kwarg
        if filter is not None:
            field, op, value = filter.field_path, filter.op_string, filter.value
        self._filters.append((field, op, value))
        return self

    def order_by(self, field: str, direction=None):
        self._order_by = field
        name = getattr(direction, 'name', str(direction)).lower() if direction is not None else 'asc'
        self._direction = 'desc' if 'desc' in name else 'asc'
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    def offset(self, n: int):
        self._offset = n
        return self

    def _matches(self, doc: dict[str, Any]) -> bool:
        for field, op, value in self._filters:
            dv = doc.get(field)
            if op == '==':
                if dv != value: return False
            elif op == 'in':
                if dv not in value: return False
            elif op in ('>=',):
                if dv < value: return False
            elif op in ('<=',):
                if dv > value: return False
            else:
                raise ValueError(f'Unsupported op {op}')
        return True

    def _items(self) -> list[FakeSnapshot]:
        col = self.client._data.get(self.collection, {})
        items = []
        for doc_id, data in col.items():
            if self._matches(data):
                d = deepcopy(data)
                d.setdefault('id', doc_id)
                items.append(FakeSnapshot(id=doc_id, _data=d, reference=FakeDocumentRef(self.client, self.collection, doc_id)))
        if self._order_by:
            items.sort(key=lambda s: (s._data.get(self._order_by) is None, s._data.get(self._order_by)), reverse=(self._direction=='desc'))
        if self._offset:
            items = items[self._offset:]
        if self._limit is not None:
            items = items[:self._limit]
        return items

    def stream(self):
        return list(self._items())

    def count(self):
        q = self
        class _CountAgg:
            def get(inner_self):
                n = len(q._items())
                class V: value = n
                return [[V()]]
        return _CountAgg()


class FakeCollection(FakeQuery):
    def __init__(self, client: 'InMemoryFirestoreClient', name: str):
        super().__init__(client, name)
        self.name = name

    def document(self, doc_id: str):
        return FakeDocumentRef(self.client, self.name, doc_id)


class FakeBatch:
    def __init__(self, client):
        self.client = client
        self._ops = []
    def delete(self, ref):
        self._ops.append(('delete', ref))
    def commit(self):
        for op, ref in self._ops:
            if op == 'delete':
                ref.delete()
        self._ops.clear()


class InMemoryFirestoreClient:
    def __init__(self):
        self._data: dict[str, dict[str, dict[str, Any]]] = {}

    def _resolve_value(self, v):
        # Recognize shared server timestamp sentinel
        if v is SERVER_TIMESTAMP or isinstance(v, ServerTimestampSentinel):
            return datetime.now(timezone.utc)
        if isinstance(v, list):
            return [self._resolve_value(x) for x in v]
        if isinstance(v, dict):
            return {k: self._resolve_value(x) for k,x in v.items()}
        return v

    def collection(self, name: str):
        return FakeCollection(self, name)

    def batch(self):
        return FakeBatch(self)
