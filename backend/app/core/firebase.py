"""Central Firebase Admin SDK initialization.

The Admin SDK is used only on the backend. Credentials are loaded from
environment-configured sources and never exposed to clients.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)


def _build_credential(settings: Settings):
    """Build credentials from env config.

    Priority:
    1. FIREBASE_CREDENTIALS_JSON (JSON string / service-account object)
    2. FIREBASE_CREDENTIALS_FILE (path to service account JSON)
    3. Application Default Credentials (for GCP/ emulator / local ADC)
    """
    import firebase_admin
    from firebase_admin import credentials

    raw_json = (
        settings.firebase_credentials_json.get_secret_value().strip()
        if settings.firebase_credentials_json
        else ""
    )
    if raw_json:
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ValueError("FIREBASE_CREDENTIALS_JSON is not valid JSON.") from exc
        if not isinstance(data, dict):
            raise ValueError("FIREBASE_CREDENTIALS_JSON must be a JSON object.")
        return credentials.Certificate(data)

    path = settings.firebase_credentials_file
    if path:
        path = path.expanduser()
        if not path.exists():
            raise FileNotFoundError(f"Firebase credentials file not found: {path}")
        return credentials.Certificate(str(path))

    return None


def _app_options(settings: Settings) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if settings.firebase_project_id:
        options["projectId"] = settings.firebase_project_id
    return options


_firebase_app = None


def get_firebase_app(settings: Settings):
    """Initialize (once) and return the Firebase Admin app."""
    global _firebase_app
    import firebase_admin

    try:
        existing = firebase_admin.get_app()
        return existing
    except ValueError:
        pass
    if _firebase_app is not None:
        return _firebase_app

    cred = _build_credential(settings)
    options = _app_options(settings)

    if cred is not None:
        app = firebase_admin.initialize_app(cred, options or None)
    else:
        app = firebase_admin.initialize_app(options=options or None)

    _firebase_app = app
    logger.info(
        "Firebase Admin initialized",
        extra={
            "firebase_project_id": options.get("projectId"),
            "has_certificate": cred is not None,
            "emulator": bool(os.environ.get("FIRESTORE_EMULATOR_HOST")),
        },
    )
    return app


def get_firestore_client(settings: Settings):
    """Return a Firestore client bound to the initialized Firebase app.

    For tests/local runs without Firebase Admin credentials/packages, falls
    back to an in-memory Firestore implementation when FIRESTORE_EMULATOR_HOST
    is not set and firebase_admin is unavailable/misconfigured.
    """
    # Explicit emulator/real Firestore path
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        app = get_firebase_app(settings)
        from firebase_admin import firestore
        return firestore.client(app=app)

    try:
        app = get_firebase_app(settings)
        from firebase_admin import firestore
        return firestore.client(app=app)
    except Exception as exc:
        if settings.environment in {"local", "development", "test"}:
            logger.warning(
                "Firebase Admin/Firestore unavailable; using in-memory Firestore store (non-production only)",
                extra={"error": str(exc)},
            )
            from app.db.memory_firestore import InMemoryFirestoreClient
            return InMemoryFirestoreClient()
        raise
