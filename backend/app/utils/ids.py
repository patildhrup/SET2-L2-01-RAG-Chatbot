"""Identifier helpers."""

from __future__ import annotations

from uuid import uuid4


def new_id() -> str:
    """Return a string UUID suitable for primary keys and API payloads."""
    return str(uuid4())
