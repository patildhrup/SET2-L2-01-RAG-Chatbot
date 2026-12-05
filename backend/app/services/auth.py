"""Account registration, login, and profile management."""

from __future__ import annotations

import logging
import secrets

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
        self._create_default_knowledge_base(user)
        logger.info(
            "User registered",
            extra={"user_id": user.id, "email": user.email},
        )
        return user, create_access_token(user.id, self._settings)

    def login(self, *, email: str, password: str) -> tuple[User, IssuedToken]:
        user = self._users.find_by_email(email.strip().lower())
        if user is None or not verify_password(password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        return user, create_access_token(user.id, self._settings)

    def authenticate_firebase(
        self,
        *,
        identity: FirebaseIdentity,
        full_name: str | None = None,
    ) -> tuple[User, IssuedToken]:
        """Find or create a local user for a verified Firebase identity."""
        user = self._users.find_by_email(identity.email)
        if user is None:
            user = self._users.add(
                email=identity.email,
                full_name=full_name or identity.name,
                # No local password for Firebase-authenticated accounts.
                password_hash=hash_password(secrets.token_urlsafe(32)),
            )
            self._create_default_knowledge_base(user)
            logger.info(
                "User created from Firebase identity",
                extra={"user_id": user.id, "email": user.email},
            )
        elif full_name and not user.full_name:
            self._users.update_profile(user, full_name=full_name)

        return user, create_access_token(user.id, self._settings)

    def get_user(self, user_id: str) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise UnauthorizedError("Account no longer exists.")
        return user

    def update_profile(self, user_id: str, *, full_name: str | None) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("Account not found.")
        return self._users.update_profile(user, full_name=full_name)

    def _create_default_knowledge_base(self, user: User) -> None:
        knowledge_base_id = new_id()
        self._knowledge_bases.add(
            knowledge_base_id=knowledge_base_id,
            owner_id=user.id,
            name=DEFAULT_KNOWLEDGE_BASE_NAME,
            description="Documents and conversations for your workspace.",
            embedding_model=self._settings.embedding_model,
            vector_collection=vector_collection_name(
                owner_id=user.id,
                knowledge_base_id=knowledge_base_id,
            ),
        )
