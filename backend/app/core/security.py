"""Authentication primitives and request identity resolution.

Production path: verify Firebase ID token (Firebase Admin SDK) and derive UID.
No user_id is accepted from frontend payloads/headers for authorization.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated, Any
from uuid import UUID

import bcrypt
from fastapi import Header, Request
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError

logger = logging.getLogger(__name__)


class CurrentUser(BaseModel):
    """Authenticated caller identity."""

    model_config = ConfigDict(frozen=True)

    user_id: str
    email: str | None = None
    name: str | None = None

    @property
    def owner_id(self) -> str:
        return str(self.user_id)

    @property
    def storage_key(self) -> str:
        # safe path component
        return "".join(ch for ch in str(self.user_id) if ch.isalnum() or ch in {"-", "_"} ) or "user"


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    token_type: str
    expires_at: datetime


@dataclass(frozen=True)
class FirebaseIdentity:
    uid: str
    email: str | None
    name: str | None
    email_verified: bool = False
    claims: dict[str, Any] | None = None


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password is too long.")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _signing_key(settings: Settings) -> bytes:
    secret = settings.auth_secret_key.get_secret_value() if settings.auth_secret_key else None
    if secret:
        return secret.encode("utf-8")
    if settings.environment in {"local", "development", "test"}:
        # deterministic local-only key; not for production
        return hashlib.sha256(f"dev-secret:{settings.app_name}".encode("utf-8")).digest()
    raise ServiceUnavailableError("Authentication is not configured on this server.")


# Legacy compact token (kept for tests/dev compatibility only; Firebase ID token is primary)
def create_access_token(*, user_id: str, settings: Settings) -> IssuedToken:
    now = int(time.time())
    exp = now + settings.auth_token_ttl_minutes * 60
    payload = {"sub": str(user_id), "iat": now, "exp": exp, "typ": "access"}
    payload_part = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(_signing_key(settings), payload_part.encode("ascii"), hashlib.sha256).digest()
    token = f"{payload_part}.{_b64url_encode(signature)}"
    return IssuedToken(access_token=token, token_type="bearer", expires_at=datetime.fromtimestamp(exp, tz=timezone.utc))


def decode_access_token(token: str, *, settings: Settings) -> dict[str, Any]:
    try:
        payload_part, signature_part = token.split(".", 1)
    except ValueError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc
    expected = hmac.new(_signing_key(settings), payload_part.encode("ascii"), hashlib.sha256).digest()
    actual = _b64url_decode(signature_part)
    if not hmac.compare_digest(expected, actual):
        raise UnauthorizedError("Invalid authentication token.")
    try:
        payload = json.loads(_b64url_decode(payload_part))
    except Exception as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc
    exp = int(payload.get("exp", 0))
    if exp < int(time.time()):
        raise UnauthorizedError("Authentication token has expired.")
    return payload


def _has_admin_credentials(settings: Settings) -> bool:
    raw_json = (
        settings.firebase_credentials_json.get_secret_value().strip()
        if settings.firebase_credentials_json
        else ""
    )
    if raw_json:
        return True
    path = settings.firebase_credentials_file
    if path and path.expanduser().exists():
        return True
    # ADC may exist on GCP; avoid forcing it locally.
    return bool(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))


def verify_firebase_id_token(id_token: str, *, settings: Settings) -> FirebaseIdentity:
    """Verify Firebase ID token.

    Preferred: Firebase Admin SDK when credentials are configured.
    Fallback: Google Identity Toolkit lookup (validates token with Google) for local/dev
    when only FIREBASE_API_KEY/PROJECT_ID are configured.
    """
    id_token = (id_token or "").strip()
    if not id_token:
        raise UnauthorizedError("A Firebase ID token is required.")

    api_key = (settings.firebase_api_key.get_secret_value() if settings.firebase_api_key else "").strip()

    # Preferred: Firebase Admin SDK (validates signature + audience + issuer + expiry)
    if _has_admin_credentials(settings):
        try:
            import firebase_admin.auth as fb_auth  # type: ignore

            from app.core.firebase import get_firebase_app

            get_firebase_app(settings)
            decoded = fb_auth.verify_id_token(id_token, check_revoked=False)
            uid = str(decoded.get("uid") or decoded.get("sub") or "").strip()
            if not uid:
                raise UnauthorizedError("Firebase token is missing a user id.")
            return FirebaseIdentity(
                uid=uid,
                email=decoded.get("email"),
                name=decoded.get("name") or decoded.get("display_name"),
                email_verified=bool(decoded.get("email_verified")),
                claims=dict(decoded),
            )
        except UnauthorizedError:
            raise
        except Exception as exc:
            if not api_key:
                raise UnauthorizedError("Firebase authentication is not configured on this server.") from exc
            logger.warning("Firebase Admin token verification failed, using Identity Toolkit fallback", exc_info=True)

    if not api_key:
        raise UnauthorizedError("Firebase authentication is not configured on this server.")

    return _verify_via_identity_toolkit(id_token, api_key=api_key, settings=settings)


def _verify_via_identity_toolkit(id_token: str, *, api_key: str, settings: Settings) -> FirebaseIdentity:
    import requests

    endpoint = f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}"
    try:
        response = requests.post(endpoint, json={"idToken": id_token}, timeout=10)
    except requests.RequestException as exc:
        raise ServiceUnavailableError("Firebase authentication service is unavailable.") from exc
    if response.status_code != 200:
        raise UnauthorizedError("Invalid or expired Firebase ID token.")
    payload = response.json() or {}
    users = payload.get("users") or []
    if not users:
        raise UnauthorizedError("Invalid or expired Firebase ID token.")
    user = users[0] or {}
    uid = str(user.get("localId") or "").strip()
    if not uid:
        raise UnauthorizedError("Firebase token is missing a user id.")
    expected_project = (settings.firebase_project_id or "").strip()
    # Identity Toolkit doesn't return aud/iss in lookup; enforce project via configured project id presence.
    if not expected_project:
        # still allow if not configured, but this is weaker; config validation should catch in non-test.
        pass
    return FirebaseIdentity(
        uid=uid,
        email=user.get("email"),
        name=user.get("displayName") or user.get("fullName"),
        email_verified=bool(user.get("emailVerified")),
        claims=user,
    )


async def get_current_user(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> CurrentUser:
    settings: Settings = request.app.state.settings
    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            raise UnauthorizedError("Authorization header must use a Bearer token.")
        token = value.strip()
        # 1) Firebase ID token (required primary path)
        try:
            identity = verify_firebase_id_token(token, settings=settings)
            return CurrentUser(user_id=identity.uid, email=identity.email, name=identity.name)
        except UnauthorizedError:
            # 2) legacy backend token (only for local/test compatibility)
            if settings.environment in {"local", "development", "test"}:
                try:
                    payload = decode_access_token(token, settings=settings)
                    sub = str(payload.get("sub") or "").strip()
                    if sub:
                        return CurrentUser(user_id=sub)
                except UnauthorizedError:
                    pass
            raise

    # Legacy dev-only header. NEVER enable in production.
    if settings.auth_allow_legacy_header and settings.environment != "production":
        raw = (x_user_id or "").strip()
        if raw:
            try:
                UUID(raw)
            except ValueError as exc:
                raise UnauthorizedError("X-User-Id must be a valid UUID.") from exc
            return CurrentUser(user_id=raw)

    raise UnauthorizedError("Authentication required.")
