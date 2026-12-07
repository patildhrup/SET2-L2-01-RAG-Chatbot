"""Shared constants for server timestamp sentinel."""

from __future__ import annotations

class ServerTimestampSentinel:
    """Marker class for server-side timestamp."""
    def __repr__(self) -> str:
        return "SERVER_TIMESTAMP"

# Single shared instance used by both FirestoreStore and InMemoryFirestoreClient
SERVER_TIMESTAMP = ServerTimestampSentinel()