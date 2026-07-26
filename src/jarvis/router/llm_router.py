"""Single-call structured LLM fallback router."""

from __future__ import annotations

import json

from loguru import logger
from pydantic import ValidationError

from jarvis.agent.context_manager import ContextManager
from jarvis.config import LLMSettings
from jarvis.llm.base import BaseLLMProvider
from jarvis.llm.errors import LLMError
from jarvis.models import LLMRouteDecision, RouteResult
from jarvis.skills.registry import SkillRegistry


class LLMRouter:
    """Ask an LLM once to select a skill or answer a normal question."""

    def __init__(
        self,
        provider: BaseLLMProvider,
        registry: SkillRegistry,
        settings: LLMSettings,
        context_manager: ContextManager,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._settings = settings
        self._context = context_manager
        self._skill_names = {skill.name for skill in registry.list_skills()}

    def _system_prompt(self) -> str:
        skills = [descriptor.model_dump() for descriptor in self._registry.descriptors()]
        compact_skills = json.dumps(skills, ensure_ascii=False, separators=(",", ":"))
        return (
            "你是 Jarvis 的单次意图路由器。只输出一个 JSON 对象，不要 Markdown。"
            "格式：{\"action\":\"use_skill|chat\",\"skill\":string|null,"
            "\"parameters\":object,\"confidence\":0到1,\"reply\":string|null}。"
            "能由技能完成时使用 use_skill；普通知识问答使用 chat 并直接在 reply 中回答。"
            "不得编造技能、不得请求 Shell、文件删除、关机或任意代码执行。"
            "每次最多选择一个技能。可用技能：" + compact_skills
        )

    @staticmethod
    def _parse_content(content: str) -> LLMRouteDecision:
        normalized = content.strip()
        if normalized.startswith("```"):
            lines = normalized.splitlines()
            if len(lines) >= 3 and lines[-1].strip() == "```":
                normalized = "\n".join(lines[1:-1])
                if normalized.lstrip().startswith("json"):
                    normalized = normalized.lstrip()[4:].lstrip()
        data = json.loads(normalized)
        return LLMRouteDecision.model_validate(data)

    def route(self, text: str) -> RouteResult:
        messages = self._context.build_messages(self._system_prompt(), text)
        try:
            response = self._provider.complete(messages, json_mode=True)
        except LLMError as exc:
            logger.warning("llm provider={} status=failed", self._provider.name)
            return RouteResult(
                status="error",
                user_input=text,
                source="llm",
                llm_called=True,
                message=f"大模型调用失败：{exc}",
            )

        logger.info(
            "llm provider={} input_tokens={} output_tokens={}",
            self._provider.name,
            response.usage.input_tokens,
            response.usage.output_tokens,
        )
        try:
            decision = self._parse_content(response.content)
        except (json.JSONDecodeError, ValidationError, ValueError, TypeError):
            logger.warning("llm provider={} status=invalid_structure", self._provider.name)
            return RouteResult(
                status="error",
                user_input=text,
                source="llm",
                llm_called=True,
                token_usage=response.usage,
                message="大模型返回内容未通过结构化校验，未执行任何操作。",
            )

        if decision.action == "chat":
            reply = decision.reply or ""
            self._context.record_chat(text, reply)
            return RouteResult(
                status="chat",
                user_input=text,
                source="llm",
                llm_called=True,
                confidence=decision.confidence,
                reply=reply,
                message=reply,
                token_usage=response.usage,
            )

        if decision.skill not in self._skill_names:
            return RouteResult(
                status="error",
                user_input=text,
                source="llm",
                llm_called=True,
                token_usage=response.usage,
                message="大模型选择了不存在的 Skill，未执行任何操作。",
            )
        if decision.confidence < self._settings.skill_confidence_threshold:
            return RouteResult(
                status="error",
                user_input=text,
                source="llm",
                llm_called=True,
                confidence=decision.confidence,
                token_usage=response.usage,
                message="指令意图不够明确，请换一种更具体的说法。",
            )
        if "confirmed" in decision.parameters:
            return RouteResult(
                status="error",
                user_input=text,
                source="llm",
                llm_called=True,
                token_usage=response.usage,
                message="大模型参数包含禁止字段，未执行任何操作。",
            )
        return RouteResult(
            status="matched",
            user_input=text,
            skill_name=decision.skill,
            confidence=decision.confidence,
            parameters=decision.parameters,
            source="llm",
            llm_called=True,
            token_usage=response.usage,
        )
