"""Authentication primitives and request identity resolution.

Passwords are hashed with bcrypt. Access tokens are compact HMAC-SHA256 signed
tokens (JWT-shaped, but implemented with the standard library so the backend
has no extra runtime dependency). The frontend treats them as opaque bearer
tokens.

The legacy `X-User-Id` header remains available for local development and the
existing test suite; production validation rejects it unless explicitly enabled.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

import bcrypt
import requests
from fastapi import Header, Request
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError


class CurrentUser(BaseModel):
    """Authenticated caller identity."""

    model_config = ConfigDict(frozen=True)

    user_id: UUID

    @property
    def owner_id(self) -> str:
        """Canonical string stored in `owner_id` columns."""
        return str(self.user_id)

    @property
    def storage_key(self) -> str:
        """Compact, filesystem/collection-safe representation."""
        return self.user_id.hex


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    token_type: str
    expires_at: datetime


@dataclass(frozen=True)
class FirebaseIdentity:
    uid: str
    email: str
    email_verified: bool
    name: str | None


def _password_material(password: str) -> bytes:
    """Pre-hash so bcrypt's 72-byte limit never truncates a password."""
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password must not be empty.")
    return bcrypt.hashpw(_password_material(password), bcrypt.gensalt()).decode(
        "utf-8"
    )


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            _password_material(password), password_hash.encode("utf-8")
        )
    except (TypeError, ValueError):
        return False


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _secret(settings: Settings) -> bytes:
    return settings.auth_secret_key.get_secret_value().encode("utf-8")


def create_access_token(user_id: UUID | str, settings: Settings) -> IssuedToken:
    now = int(time.time())
    expires = now + settings.auth_token_ttl_minutes * 60
    header = _b64encode(
        json.dumps(
            {"alg": "HS256", "typ": "JWT"}, separators=(",", ":")
        ).encode("utf-8")
    )
    payload = _b64encode(
        json.dumps(
            {"sub": str(user_id), "iat": now, "exp": expires, "typ": "access"},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = _b64encode(
        hmac.new(_secret(settings), signing_input, hashlib.sha256).digest()
    )
    return IssuedToken(
        access_token=f"{header}.{payload}.{signature}",
        token_type="bearer",
        expires_at=datetime.fromtimestamp(expires, tz=timezone.utc),
    )


def decode_access_token(token: str, settings: Settings) -> UUID:
    try:
        header, payload, signature = token.split(".")
    except ValueError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    signing_input = f"{header}.{payload}".encode("ascii")
    expected = _b64encode(
        hmac.new(_secret(settings), signing_input, hashlib.sha256).digest()
    )
    if not secrets.compare_digest(signature, expected):
        raise UnauthorizedError("Invalid authentication token.")

    try:
        claims = json.loads(_b64decode(payload))
    except (ValueError, json.JSONDecodeError) as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    if claims.get("typ") != "access":
        raise UnauthorizedError("Invalid authentication token.")

    try:
        expires = int(claims["exp"])
    except (KeyError, TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    if expires <= int(time.time()):
        raise UnauthorizedError(
            "Session expired.", details={"reason": "expired"}
        )

    try:
        return UUID(str(claims["sub"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc


def _identity_from_payload(payload: dict, settings: Settings) -> FirebaseIdentity:
    project_id = (settings.firebase_project_id or "").strip()
    if project_id:
        valid_issuers = {
            f"https://securetoken.google.com/{project_id}",
            "accounts.google.com",
            "https://accounts.google.com",
        }
        issuer = str(payload.get("iss", ""))
        audience = str(payload.get("aud", ""))
        if issuer not in valid_issuers or audience != project_id:
            raise UnauthorizedError("Firebase token is not valid for this project.")

    email = str(payload.get("email", "")).strip().lower()
    subject = str(payload.get("sub") or payload.get("user_id") or payload.get("localId") or "").strip()
    if not subject or not email:
        raise UnauthorizedError("Firebase token is missing required identity claims.")

    email_verified_raw = payload.get("email_verified")
    email_verified = str(email_verified_raw).lower() in {"1", "true", "yes"}
    name = payload.get("name") or payload.get("display_name") or payload.get("displayName")
    name = str(name).strip() if isinstance(name, str) and name.strip() else None

    return FirebaseIdentity(
        uid=subject,
        email=email,
        email_verified=email_verified,
        name=name,
    )


def _verify_via_google_tokeninfo(id_token: str, settings: Settings) -> FirebaseIdentity:
    try:
        response = requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": id_token.strip()},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise ServiceUnavailableError(
            "Could not verify Firebase authentication right now."
        ) from exc

    if response.status_code != 200:
        raise UnauthorizedError("Invalid or expired Firebase token.")

    try:
        payload = response.json()
    except ValueError as exc:
        raise UnauthorizedError("Invalid Firebase token.") from exc

    return _identity_from_payload(payload, settings)


def _verify_via_firebase_lookup(id_token: str, settings: Settings) -> FirebaseIdentity:
    """Fallback verification via Firebase Identity Toolkit (works for Firebase ID tokens)."""
    api_key = settings.firebase_api_key.get_secret_value().strip() if settings.firebase_api_key else ""
    if not api_key:
        raise UnauthorizedError("Invalid or expired Firebase token.")

    try:
        response = requests.post(
            f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}",
            json={"idToken": id_token.strip()},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise ServiceUnavailableError(
            "Could not verify Firebase authentication right now."
        ) from exc

    if response.status_code != 200:
        raise UnauthorizedError("Invalid or expired Firebase token.")

    try:
        payload = response.json()
    except ValueError as exc:
        raise UnauthorizedError("Invalid Firebase token.") from exc

    users = payload.get("users") or []
    if not users:
        raise UnauthorizedError("Invalid or expired Firebase token.")

    user = users[0]
    identity = _identity_from_payload(
        {
            "sub": user.get("localId"),
            "email": user.get("email"),
            "email_verified": user.get("emailVerified", False),
            "name": user.get("displayName"),
        },
        Settings(**{**settings.model_dump(), "firebase_project_id": None}),
    )
    # Re-run project/audience check is not applicable for lookup response; we already
    # trusted this Firebase project via its API key + token validity.
    return identity


def verify_firebase_id_token(id_token: str, settings: Settings) -> FirebaseIdentity:
    """Verify a Firebase ID token.

    Uses Google's tokeninfo endpoint first, then falls back to Firebase
    Identity Toolkit lookup (which validates Firebase-issued ID tokens).
    """
    if not id_token or not id_token.strip():
        raise UnauthorizedError("Missing Firebase token.")

    try:
        return _verify_via_google_tokeninfo(id_token, settings)
    except UnauthorizedError:
        # Fallback for Firebase ID tokens not accepted by tokeninfo in this environment.
        return _verify_via_firebase_lookup(id_token, settings)


async def get_current_user(
    request: Request,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> CurrentUser:
    settings: Settings = request.app.state.settings

    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise UnauthorizedError("Invalid authorization header.")
        return CurrentUser(
            user_id=decode_access_token(token.strip(), settings)
        )

    if settings.auth_allow_legacy_header and x_user_id and x_user_id.strip():
        try:
            return CurrentUser(user_id=UUID(x_user_id.strip()))
        except ValueError as exc:
            raise UnauthorizedError("Invalid 'X-User-Id' header.") from exc

    raise UnauthorizedError("Authentication required.")
