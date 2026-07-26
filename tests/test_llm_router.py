import json
from typing import Any

from jarvis.agent.context_manager import ContextManager
from jarvis.config import LLMSettings, RouterSettings
from jarvis.llm.base import BaseLLMProvider
from jarvis.llm.errors import LLMProviderError
from jarvis.models import ChatMessage, LLMResponse, TokenUsage
from jarvis.router.intent_router import IntentRouter
from jarvis.router.llm_router import LLMRouter
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill


class FakeProvider(BaseLLMProvider):
    name = "fake"

    def __init__(self, content: str | None = None, error: bool = False) -> None:
        self.content = content or "{}"
        self.error = error
        self.calls: list[list[ChatMessage]] = []

    def complete(
        self, messages: list[ChatMessage], *, json_mode: bool = False
    ) -> LLMResponse:
        self.calls.append(messages)
        assert json_mode is True
        if self.error:
            raise LLMProviderError("simulated outage")
        return LLMResponse(
            content=self.content,
            usage=TokenUsage(input_tokens=30, output_tokens=10),
            model="fake-model",
        )


def make_llm_router(provider: FakeProvider) -> tuple[LLMRouter, SkillRegistry]:
    registry = SkillRegistry([TimeSkill()])
    settings = LLMSettings(enabled=True, skill_confidence_threshold=0.7)
    router = LLMRouter(
        provider,
        registry,
        settings,
        ContextManager(None, history_turns=0, max_input_tokens=2000),
    )
    return router, registry


def decision(**overrides: Any) -> str:
    data: dict[str, Any] = {
        "action": "chat",
        "skill": None,
        "parameters": {},
        "confidence": 0.9,
        "reply": "这是回答。",
    }
    data.update(overrides)
    return json.dumps(data, ensure_ascii=False)


def test_llm_router_returns_chat_reply() -> None:
    provider = FakeProvider(decision())
    router, _ = make_llm_router(provider)

    result = router.route("什么是窗口函数")

    assert result.status == "chat"
    assert result.reply == "这是回答。"
    assert result.llm_called is True
    assert result.token_usage.input_tokens == 30


def test_llm_router_returns_validated_skill_selection() -> None:
    provider = FakeProvider(
        decision(
            action="use_skill",
            skill="time_skill",
            parameters={"operation": "timer", "seconds": 60},
            confidence=0.95,
            reply=None,
        )
    )
    router, _ = make_llm_router(provider)

    result = router.route("帮我计时一分钟")

    assert result.status == "matched"
    assert result.skill_name == "time_skill"
    assert result.parameters == {"operation": "timer", "seconds": 60}
    assert result.source == "llm"


def test_llm_router_rejects_unknown_skill_and_forbidden_confirmation() -> None:
    unknown, _ = make_llm_router(
        FakeProvider(
            decision(
                action="use_skill",
                skill="shell_skill",
                confidence=0.99,
                reply=None,
            )
        )
    )
    forbidden, _ = make_llm_router(
        FakeProvider(
            decision(
                action="use_skill",
                skill="time_skill",
                parameters={"operation": "timer", "seconds": 1, "confirmed": True},
                confidence=0.99,
                reply=None,
            )
        )
    )

    assert unknown.route("执行命令").status == "error"
    assert forbidden.route("计时").status == "error"


def test_invalid_or_low_confidence_response_never_executes() -> None:
    invalid, _ = make_llm_router(FakeProvider("not json"))
    low, _ = make_llm_router(
        FakeProvider(
            decision(
                action="use_skill",
                skill="time_skill",
                parameters={"operation": "current_time"},
                confidence=0.2,
                reply=None,
            )
        )
    )

    assert invalid.route("unknown").status == "error"
    assert low.route("unknown").status == "error"


def test_provider_failure_returns_clear_error() -> None:
    router, _ = make_llm_router(FakeProvider(error=True))

    result = router.route("普通问题")

    assert result.status == "error"
    assert result.llm_called is True
    assert "调用失败" in result.message


def test_local_command_does_not_call_llm() -> None:
    provider = FakeProvider(decision())
    llm_router, registry = make_llm_router(provider)
    router = IntentRouter(
        RuleRouter(registry, RouterSettings()),
        llm_router,
        allow_llm_fallback=True,
    )

    result = router.route("现在几点")

    assert result.status == "matched"
    assert result.source == "local"
    assert result.llm_called is False
    assert provider.calls == []


def test_unknown_command_uses_llm_only_once() -> None:
    provider = FakeProvider(decision())
    llm_router, registry = make_llm_router(provider)
    router = IntentRouter(
        RuleRouter(registry, RouterSettings()),
        llm_router,
        allow_llm_fallback=True,
    )

    result = router.route("解释一下数据库索引")

    assert result.status == "chat"
    assert len(provider.calls) == 1
    system_prompt = provider.calls[0][0].content
    assert "time_skill" in system_prompt
    assert "源代码" not in system_prompt


def test_unavailable_llm_does_not_block_local_skills() -> None:
    registry = SkillRegistry([TimeSkill()])
    router = IntentRouter(
        RuleRouter(registry, RouterSettings()),
        None,
        allow_llm_fallback=True,
        llm_unavailable_reason="LLM 配置错误",
    )

    assert router.route("现在几点").status == "matched"
    unavailable = router.route("普通问题")
    assert unavailable.status == "error"
    assert unavailable.message == "LLM 配置错误"


def test_disabled_llm_preserves_local_unmatched_result() -> None:
    registry = SkillRegistry([TimeSkill()])
    router = IntentRouter(
        RuleRouter(registry, RouterSettings()),
        None,
        allow_llm_fallback=True,
    )

    result = router.route("普通问题")

    assert result.status == "unmatched"
    assert result.llm_called is False
