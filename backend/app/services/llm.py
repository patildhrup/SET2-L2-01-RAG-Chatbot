"""Groq chat-model construction.

Generation orchestration (prompting, retries, streaming, metrics) lives in
``app.services.generation``; this module only builds the LangChain client.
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
            timeout=settings.llm_timeout_seconds,
            max_retries=0,  # retries are handled by GenerationService
        )
    except Exception as exc:  # pragma: no cover - provider/version specific
        raise ConfigurationError("Failed to initialise the Groq client.") from exc
