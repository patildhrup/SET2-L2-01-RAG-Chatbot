"""Aggregates all v1 routers.

Feature routers (knowledge bases, documents, chat) are added here as they are
implemented; each keeps its own module and prefix.
"""

from fastapi import APIRouter

from app.api.v1 import auth, chat, chat_flat, documents, documents_flat, health, knowledge_bases

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(knowledge_bases.router)
api_router.include_router(documents.router)       # legacy nested under knowledge-bases
api_router.include_router(documents_flat.router)  # flat /documents endpoints
api_router.include_router(chat.router)            # legacy nested under knowledge-bases
api_router.include_router(chat_flat.router)       # flat /chat endpoints
