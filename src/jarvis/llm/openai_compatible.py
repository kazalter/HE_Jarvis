"""OpenAI-compatible Chat Completions provider."""

from __future__ import annotations

from typing import Any

import httpx

from jarvis.llm.base import BaseLLMProvider
from jarvis.llm.errors import LLMProviderError
from jarvis.models import ChatMessage, LLMResponse, TokenUsage


class OpenAICompatibleProvider(BaseLLMProvider):
    name = "openai_compatible"

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str,
        max_output_tokens: int,
        timeout_seconds: float,
        client: httpx.Client | None = None,
    ) -> None:
        self._model = model
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._max_output_tokens = max_output_tokens
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def complete(
        self, messages: list[ChatMessage], *, json_mode: bool = False
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [message.model_dump() for message in messages],
            "temperature": 0,
            "max_tokens": self._max_output_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            response = self._client.post(
                self._url,
                headers=self._headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError("OpenAI-compatible 请求失败或返回格式无效。") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMProviderError("OpenAI-compatible Provider 返回了空内容。")

        usage = data.get("usage") or {}
        return LLMResponse(
            content=content,
            model=str(data.get("model") or self._model),
            usage=TokenUsage(
                input_tokens=int(usage.get("prompt_tokens") or 0),
                output_tokens=int(usage.get("completion_tokens") or 0),
            ),
        )
