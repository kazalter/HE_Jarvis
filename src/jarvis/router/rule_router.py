"""Deterministic local intent routing."""

from pydantic import ValidationError

from jarvis.config import RouterSettings
from jarvis.models import RouteResult, UserCommand
from jarvis.skills.registry import SkillRegistry


class RuleRouter:
    """Route inputs by local skill scores without using an LLM."""

    def __init__(self, registry: SkillRegistry, settings: RouterSettings) -> None:
        self._registry = registry
        self._settings = settings

    def route(self, text: str) -> RouteResult:
        try:
            normalized_text = UserCommand(text=text).text
        except ValidationError:
            return RouteResult(
                status="invalid",
                user_input="",
                message="请输入 1 到 2000 个字符的有效指令。",
            )

        match = self._registry.best_match(normalized_text)
        if match is None or match.confidence < self._settings.confirmation_threshold:
            return RouteResult(
                status="unmatched",
                user_input=normalized_text,
                confidence=match.confidence if match else 0.0,
                message="暂时无法识别该指令。",
            )

        if match.confidence < self._settings.local_match_threshold:
            return RouteResult(
                status="confirmation_required",
                user_input=normalized_text,
                skill_name=match.skill_name,
                confidence=match.confidence,
                parameters=match.extracted_parameters,
                message=f"可能需要使用 {match.skill_name}，请确认后再执行。",
                requires_confirmation=True,
            )

        return RouteResult(
            status="matched",
            user_input=normalized_text,
            skill_name=match.skill_name,
            confidence=match.confidence,
            parameters=match.extracted_parameters,
        )
