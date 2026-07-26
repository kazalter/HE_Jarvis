"""LLM provider construction from validated settings."""

from __future__ import annotations

import os

from jarvis.config import LLMSettings
from jarvis.llm.base import BaseLLMProvider
from jarvis.llm.errors import LLMConfigurationError
from jarvis.llm.ollama_provider import OllamaProvider
from jarvis.llm.openai_compatible import OpenAICompatibleProvider


def create_llm_provider(settings: LLMSettings) -> BaseLLMProvider | None:
    if not settings.enabled:
        return None
    if settings.provider == "ollama":
        return OllamaProvider(
            model=settings.model,
            base_url=settings.base_url,
            max_output_tokens=settings.max_output_tokens,
            timeout_seconds=settings.request_timeout_seconds,
        )

    api_key = os.getenv(settings.api_key_env)
    if not api_key:
        raise LLMConfigurationError(
            f"未设置 OpenAI-compatible API Key 环境变量：{settings.api_key_env}"
        )
    return OpenAICompatibleProvider(
        model=settings.model,
        base_url=settings.base_url,
        api_key=api_key,
        max_output_tokens=settings.max_output_tokens,
        timeout_seconds=settings.request_timeout_seconds,
    )
