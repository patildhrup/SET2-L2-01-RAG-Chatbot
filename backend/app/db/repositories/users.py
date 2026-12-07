"""Tenant-scoped persistence for user accounts."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        email: str,
        full_name: str | None,
        password_hash: str | None,
    ) -> User:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=password_hash,
        )
        self._session.add(user)
        self._session.flush()
        return user

    def get(self, user_id: str) -> User | None:
        return self._session.get(User, user_id)

    def find_by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email))

    def update_profile(
        self, user: User, *, full_name: str | None
    ) -> User:
        user.full_name = full_name
        self._session.flush()
        return user
