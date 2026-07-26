from typing import Any

from jarvis.cli import JarvisCLI
from jarvis.config import RouterSettings, SafetySettings
from jarvis.models import SkillMatch, SkillResult
from jarvis.router.rule_router import RuleRouter
from jarvis.safety.guard import SafetyGuard
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.base import BaseSkill
from jarvis.skills.registry import SkillRegistry


class RiskySkill(BaseSkill):
    name = "risky"
    description = "test"
    examples = ("test",)

    def __init__(self, risk: RiskLevel) -> None:
        self.risk = risk
        self.executions = 0

    def match(self, text: str) -> SkillMatch:
        return SkillMatch(skill_name=self.name, confidence=1.0)

    def risk_level(self, text: str, **kwargs: Any) -> RiskLevel:
        return self.risk

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        self.executions += 1
        return SkillResult(success=True, message="executed")


def make_registry(skill: BaseSkill) -> SkillRegistry:
    settings = SafetySettings(require_confirmation_for_high_risk=True)
    return SkillRegistry([skill], SafetyGuard(settings))


def test_high_risk_operation_requires_confirmation_before_execution() -> None:
    skill = RiskySkill(RiskLevel.HIGH)
    registry = make_registry(skill)

    result = registry.execute(skill.name, "test")

    assert result.success is False
    assert result.requires_confirmation is True
    assert skill.executions == 0

    confirmed = registry.execute(skill.name, "test", confirmed=True)
    assert confirmed.success is True
    assert skill.executions == 1


def test_critical_operation_is_denied_even_when_confirmed() -> None:
    skill = RiskySkill(RiskLevel.CRITICAL)
    result = make_registry(skill).execute(skill.name, "test", confirmed=True)

    assert result.success is False
    assert result.requires_confirmation is False
    assert skill.executions == 0


def test_cli_requires_exact_confirmation_phrase() -> None:
    skill = RiskySkill(RiskLevel.HIGH)
    registry = make_registry(skill)
    outputs: list[str] = []
    cli = JarvisCLI(
        RuleRouter(registry, RouterSettings()),
        registry,
        input_function=lambda _: "确认执行",
        output_function=outputs.append,
    )

    cli.handle_input("test")

    assert skill.executions == 1
    assert outputs[-1] == "Jarvis：executed"


def test_cli_cancels_high_risk_operation_without_exact_phrase() -> None:
    skill = RiskySkill(RiskLevel.HIGH)
    registry = make_registry(skill)
    outputs: list[str] = []
    cli = JarvisCLI(
        RuleRouter(registry, RouterSettings()),
        registry,
        input_function=lambda _: "是",
        output_function=outputs.append,
    )

    cli.handle_input("test")

    assert skill.executions == 0
    assert outputs[-1] == "Jarvis：操作已取消。"


def test_medium_operation_is_allowed_and_recorded() -> None:
    skill = RiskySkill(RiskLevel.MEDIUM)
    result = make_registry(skill).execute(skill.name, "test")

    assert result.success is True
    assert skill.executions == 1
