"""Lightweight record objects for Firestore-backed repositories.

Using simple attribute objects keeps service/API code stable (they access
`.id`, `.owner_id`, etc.) without SQLAlchemy ORM models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_dt(value: Any) -> Any:
    # Firestore may return DatetimeWithNanoseconds (has tzinfo) or sentinel.
    if value is None:
        return None
    if hasattr(value, "timestamp") and hasattr(value, "isoformat"):
        # convert google datetime to stdlib datetime for JSON/Pydantic stability
        try:
            return datetime.fromtimestamp(value.timestamp(), tz=timezone.utc)
        except Exception:
            return value
    return value


@dataclass
class Record:
    id: str
    data: dict[str, Any] = field(default_factory=dict)

    def __getattr__(self, name: str) -> Any:
        if name in self.data:
            return _coerce_dt(self.data[name])
        raise AttributeError(name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in {"id", "data"}:
            super().__setattr__(name, value)
        else:
            self.data[name] = value

    def get(self, key: str, default: Any = None) -> Any:
        return _coerce_dt(self.data.get(key, default))

    def to_dict(self) -> dict[str, Any]:
        out = {"id": self.id}
        for k, v in self.data.items():
            out[k] = _coerce_dt(v)
        return out


def as_record(data: dict[str, Any] | None) -> Record | None:
    if data is None:
        return None
    d = dict(data)
    rid = str(d.pop("id", d.get("uid") or d.get("document_id") or d.get("conversation_id") or d.get("message_id") or ""))
    # normalize common timestamp fields
    for key in ("created_at", "updated_at"):
        if key in d:
            d[key] = _coerce_dt(d[key])
    return Record(id=rid, data=d)
