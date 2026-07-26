"""Registration, matching, and controlled execution of skills."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from jarvis.config import SafetySettings
from jarvis.models import SkillDescriptor, SkillMatch, SkillResult
from jarvis.safety.guard import SafetyGuard
from jarvis.skills.base import BaseSkill


class SkillRegistry:
    """Owns all available skills and is the only skill execution gateway."""

    def __init__(
        self,
        skills: Iterable[BaseSkill] | None = None,
        safety_guard: SafetyGuard | None = None,
    ) -> None:
        self._skills: dict[str, BaseSkill] = {}
        self._safety_guard = safety_guard or SafetyGuard(SafetySettings())
        for skill in skills or ():
            self.register(skill)

    def register(self, skill: BaseSkill) -> None:
        if not skill.name.strip():
            raise ValueError("Skill 名称不能为空")
        if skill.name in self._skills:
            raise ValueError(f"Skill 已注册：{skill.name}")
        self._skills[skill.name] = skill

    def get(self, skill_name: str) -> BaseSkill:
        try:
            return self._skills[skill_name]
        except KeyError as exc:
            raise KeyError(f"Skill 未注册：{skill_name}") from exc

    def list_skills(self) -> tuple[BaseSkill, ...]:
        return tuple(self._skills.values())

    def descriptors(self) -> tuple[SkillDescriptor, ...]:
        """Return compact LLM-safe metadata without exposing source code."""

        return tuple(skill.descriptor() for skill in self._skills.values())

    def best_match(self, text: str) -> SkillMatch | None:
        normalized_text = text.strip()
        if not normalized_text:
            return None

        matches = (skill.match(normalized_text) for skill in self._skills.values())
        return max(matches, key=lambda item: item.confidence, default=None)

    def execute(
        self,
        skill_name: str,
        text: str,
        *,
        confirmed: bool = False,
        **parameters: Any,
    ) -> SkillResult:
        """Authorize and execute a named skill through the registry gateway."""

        skill = self.get(skill_name)
        risk_level = skill.risk_level(text, **parameters)
        decision = self._safety_guard.authorize(risk_level, confirmed=confirmed)
        if not decision.allowed:
            return SkillResult(
                success=False,
                message=decision.message,
                data={"risk_level": risk_level.value},
                requires_confirmation=decision.requires_confirmation,
            )
        return skill.execute(text, **parameters)
