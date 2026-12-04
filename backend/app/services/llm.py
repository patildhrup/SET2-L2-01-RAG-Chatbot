"""Groq chat-model construction.

Prompting, retrieval orchestration, and streaming belong in the generation and
chat services that will be added next; this module only builds the client.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_groq import ChatGroq

from app.core.config import Settings
from app.core.exceptions import ConfigurationError


def build_chat_model(settings: Settings) -> BaseChatModel:
    api_key = (
        settings.groq_api_key.get_secret_value().strip()
        if settings.groq_api_key
        else ""
    )
    if not api_key:
        raise ConfigurationError("GROQ_API_KEY is not configured.")

    try:
        return ChatGroq(
            model_name=settings.groq_model,
            groq_api_key=api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )
    except Exception as exc:  # pragma: no cover - provider/version specific
        raise ConfigurationError("Failed to initialise the Groq client.") from exc
