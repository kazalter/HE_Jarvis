import json

import httpx
import pytest

from jarvis.config import LLMSettings
from jarvis.llm.errors import LLMConfigurationError, LLMProviderError
from jarvis.llm.factory import create_llm_provider
from jarvis.llm.ollama_provider import OllamaProvider
from jarvis.llm.openai_compatible import OpenAICompatibleProvider
from jarvis.models import ChatMessage


def test_ollama_provider_uses_json_mode_and_reads_usage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert request.url == "http://localhost:11434/api/chat"
        assert payload["format"] == "json"
        assert payload["stream"] is False
        assert payload["think"] is False
        return httpx.Response(
            200,
            json={
                "model": "qwen3",
                "message": {"content": '{"action":"chat"}'},
                "prompt_eval_count": 20,
                "eval_count": 5,
            },
        )

    provider = OllamaProvider(
        model="qwen3",
        base_url="http://localhost:11434",
        max_output_tokens=500,
        timeout_seconds=10,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    response = provider.complete([ChatMessage(role="user", content="你好")], json_mode=True)

    assert response.content == '{"action":"chat"}'
    assert response.usage.input_tokens == 20
    assert response.usage.output_tokens == 5


def test_openai_compatible_provider_sends_bearer_key_and_json_format() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert request.url == "https://llm.example/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer secret-test-key"
        assert payload["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [{"message": {"content": '{"action":"chat"}'}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 4},
            },
        )

    provider = OpenAICompatibleProvider(
        model="test-model",
        base_url="https://llm.example/v1",
        api_key="secret-test-key",
        max_output_tokens=100,
        timeout_seconds=10,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    response = provider.complete([ChatMessage(role="user", content="hello")], json_mode=True)

    assert response.usage.model_dump() == {"input_tokens": 11, "output_tokens": 4}


def test_provider_converts_http_failure_to_clear_error() -> None:
    provider = OllamaProvider(
        model="qwen3",
        base_url="http://localhost:11434",
        max_output_tokens=100,
        timeout_seconds=10,
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(500))
        ),
    )

    with pytest.raises(LLMProviderError, match="Ollama"):
        provider.complete([ChatMessage(role="user", content="hello")])


def test_openai_factory_reads_key_only_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = LLMSettings(
        enabled=True,
        provider="openai_compatible",
        model="test",
        base_url="https://llm.example/v1",
        api_key_env="TEST_JARVIS_API_KEY",
    )
    monkeypatch.delenv("TEST_JARVIS_API_KEY", raising=False)

    with pytest.raises(LLMConfigurationError, match="TEST_JARVIS_API_KEY"):
        create_llm_provider(settings)

    monkeypatch.setenv("TEST_JARVIS_API_KEY", "secret")
    provider = create_llm_provider(settings)
    assert isinstance(provider, OpenAICompatibleProvider)


def test_disabled_llm_factory_returns_none() -> None:
    assert create_llm_provider(LLMSettings(enabled=False)) is None
