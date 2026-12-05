"""Aggregates all v1 routers.

Feature routers (knowledge bases, documents, chat) are added here as they are
implemented; each keeps its own module and prefix.
"""

from fastapi import APIRouter

from app.api.v1 import auth, chat, documents, health, knowledge_bases

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(knowledge_bases.router)
api_router.include_router(documents.router)
api_router.include_router(chat.router)
