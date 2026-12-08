"""NVIDIA chat-model construction.

Generation orchestration (prompting, retries, streaming, metrics) lives in
``app.services.generation``; this module only builds the LangChain client.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from app.core.config import Settings
from app.core.exceptions import ConfigurationError


def build_chat_model(settings: Settings) -> BaseChatModel:
    api_key = (
        settings.nvidia_api_key.get_secret_value().strip()
        if settings.nvidia_api_key
        else ""
    )
    if not api_key:
        raise ConfigurationError("NVIDIA_API_KEY is not configured.")

    try:
        from langchain_nvidia_ai_endpoints import ChatNVIDIA
    except Exception as exc:  # pragma: no cover - dependency/import specific
        raise ConfigurationError(
            "langchain-nvidia-ai-endpoints is not installed."
        ) from exc

    kwargs: dict[str, object] = {
        "model": settings.nvidia_model,
        "api_key": api_key,
        "temperature": settings.llm_temperature,
        "max_completion_tokens": settings.llm_max_tokens,
    }
    base_url = (settings.nvidia_base_url or "").strip()
    if base_url:
        kwargs["base_url"] = base_url

    try:
        return ChatNVIDIA(**kwargs)
    except Exception as exc:  # pragma: no cover - provider/version specific
        raise ConfigurationError("Failed to initialise the NVIDIA client.") from exc
