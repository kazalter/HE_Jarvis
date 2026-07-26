"""Ollama local chat provider."""

from __future__ import annotations

from typing import Any

import httpx

from jarvis.llm.base import BaseLLMProvider
from jarvis.llm.errors import LLMProviderError
from jarvis.models import ChatMessage, LLMResponse, TokenUsage


class OllamaProvider(BaseLLMProvider):
    name = "ollama"

    def __init__(
        self,
        model: str,
        base_url: str,
        max_output_tokens: int,
        timeout_seconds: float,
        client: httpx.Client | None = None,
    ) -> None:
        self._model = model
        self._url = f"{base_url.rstrip('/')}/api/chat"
        self._max_output_tokens = max_output_tokens
        self._client = client or httpx.Client(timeout=timeout_seconds)

    def complete(
        self, messages: list[ChatMessage], *, json_mode: bool = False
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [message.model_dump() for message in messages],
            "stream": False,
            "think": False,
            "options": {
                "temperature": 0,
                "num_predict": self._max_output_tokens,
            },
        }
        if json_mode:
            payload["format"] = "json"

        try:
            response = self._client.post(self._url, json=payload)
            response.raise_for_status()
            data = response.json()
            content = data["message"]["content"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise LLMProviderError("Ollama 请求失败或返回格式无效。") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMProviderError("Ollama 返回了空内容。")

        return LLMResponse(
            content=content,
            model=str(data.get("model") or self._model),
            usage=TokenUsage(
                input_tokens=int(data.get("prompt_eval_count") or 0),
                output_tokens=int(data.get("eval_count") or 0),
            ),
        )
