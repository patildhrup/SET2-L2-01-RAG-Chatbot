"""Account registration, login, and profile management."""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError
from app.core.security import (
    FirebaseIdentity,
    IssuedToken,
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.models import User
from app.db.repositories.knowledge_bases import KnowledgeBaseRepository
from app.db.repositories.users import UserRepository
from app.utils.ids import new_id
from app.vectorstore.chroma import vector_collection_name

logger = logging.getLogger(__name__)

DEFAULT_KNOWLEDGE_BASE_NAME = "My Knowledge Base"


class AuthService:
    def __init__(
        self,
        *,
        users: UserRepository,
        knowledge_bases: KnowledgeBaseRepository,
        settings: Settings,
    ) -> None:
        self._users = users
        self._knowledge_bases = knowledge_bases
        self._settings = settings

    def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str | None,
    ) -> tuple[User, IssuedToken]:
        normalized = email.strip().lower()
        if self._users.find_by_email(normalized) is not None:
            raise ConflictError("An account with this email already exists.")
        user = self._users.add(
            email=normalized,
            full_name=full_name,
            password_hash=hash_password(password),
        )
        self._ensure_default_knowledge_base(str(user.id))
        token = create_access_token(user_id=str(user.id), settings=self._settings)
        return user, token

    def authenticate(
        self,
        *,
        email: str,
        password: str,
    ) -> tuple[User, IssuedToken]:
        normalized = email.strip().lower()
        user = self._users.find_by_email(normalized)
        if user is None or not user.password_hash or not verify_password(password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        self._ensure_default_knowledge_base(str(user.id))
        token = create_access_token(user_id=str(user.id), settings=self._settings)
        return user, token

    def authenticate_firebase(self, *, identity: FirebaseIdentity) -> tuple[User, IssuedToken]:
        """Upsert user by Firebase UID and ensure default knowledge base."""
        existing = self._users.get(identity.uid)
        if existing is None:
            user = User(
                id=identity.uid,
                email=(identity.email or "").strip().lower() or None,
                full_name=identity.name,
                password_hash=None,
            )
            self._users._session.add(user)
            self._users._session.flush()
        else:
            user = existing
            if identity.email:
                user.email = identity.email.strip().lower()
            if identity.name:
                user.full_name = identity.name
            self._users._session.flush()
        self._ensure_default_knowledge_base(identity.uid)
        token = IssuedToken(access_token="", token_type="bearer", expires_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc))
        return user, token

    def get_user(self, user_id: str) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    def update_profile(self, *, user_id: str, full_name: str | None) -> User:
        user = self.get_user(user_id)
        return self._users.update_profile(user, full_name=full_name)

    def _ensure_default_knowledge_base(self, owner_id: str) -> None:
        if self._knowledge_bases.count(owner_id=owner_id) > 0:
            return
        kb_id = new_id()
        try:
            self._knowledge_bases.add(
                owner_id=owner_id,
                name=DEFAULT_KNOWLEDGE_BASE_NAME,
                description="Your default workspace for uploaded documents.",
                embedding_model=self._settings.embedding_model,
                vector_collection=vector_collection_name(kb_id),
                knowledge_base_id=kb_id,
            )
        except ConflictError:
            return
        except Exception:
            logger.exception("Could not create default knowledge base", extra={"owner_id": owner_id})
