"""Abstract interface implemented by every Jarvis skill."""

from abc import ABC, abstractmethod
from typing import Any

from jarvis.models import SkillDescriptor, SkillMatch, SkillResult
from jarvis.safety.permissions import RiskLevel


class BaseSkill(ABC):
    """Common contract for locally executable capabilities."""

    name: str
    description: str
    examples: tuple[str, ...]
    llm_parameters: dict[str, str] = {}

    def descriptor(self) -> SkillDescriptor:
        """Return the compact metadata exposed to an LLM router."""

        return SkillDescriptor(
            name=self.name,
            description=self.description,
            parameters=self.llm_parameters,
        )

    @abstractmethod
    def match(self, text: str) -> SkillMatch:
        """Score this skill against normalized user text."""

    def can_handle(self, text: str) -> bool:
        """Return whether this skill recognizes the input with any confidence."""

        return self.match(text).confidence > 0.0

    def risk_level(self, text: str, **kwargs: Any) -> RiskLevel:
        """Return the risk level before execution; safe queries default to LOW."""

        return RiskLevel.LOW

    @abstractmethod
    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        """Execute the skill and return a standard result without printing."""
