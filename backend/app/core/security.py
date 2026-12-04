"""Identity resolution.

Authentication is intentionally a seam in this foundation. The current
implementation trusts an ``X-User-Id`` header and is suitable for local
development only. Replace ``get_current_user`` with JWT/session verification
later; the rest of the application only depends on ``CurrentUser``.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Header
from pydantic import BaseModel, ConfigDict

from app.core.exceptions import UnauthorizedError


class CurrentUser(BaseModel):
    """Authenticated caller identity."""

    model_config = ConfigDict(frozen=True)

    user_id: UUID

    @property
    def owner_id(self) -> str:
        """Canonical string stored in ``owner_id`` columns."""
        return str(self.user_id)

    @property
    def storage_key(self) -> str:
        """Compact, filesystem/collection-safe representation."""
        return self.user_id.hex


async def get_current_user(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> CurrentUser:
    if not x_user_id or not x_user_id.strip():
        raise UnauthorizedError("Missing 'X-User-Id' header.")
    try:
        return CurrentUser(user_id=UUID(x_user_id.strip()))
    except ValueError as exc:
        raise UnauthorizedError("Invalid 'X-User-Id' header.") from exc
