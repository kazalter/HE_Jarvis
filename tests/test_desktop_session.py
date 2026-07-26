from datetime import datetime

from jarvis.config import RouterSettings, SafetySettings
from jarvis.desktop.session import DesktopSession
from jarvis.models import RouteResult, SkillMatch, SkillResult
from jarvis.router.rule_router import RuleRouter
from jarvis.safety.guard import SafetyGuard
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.base import BaseSkill
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill


class HighRiskSkill(BaseSkill):
    name = "high_risk_test"
    description = "test"
    examples = ("危险测试",)

    def match(self, text: str) -> SkillMatch:
        return SkillMatch(skill_name=self.name, confidence=1.0)

    def risk_level(self, text: str, **kwargs: object) -> RiskLevel:
        return RiskLevel.HIGH

    def execute(self, text: str, **kwargs: object) -> SkillResult:
        return SkillResult(success=True, message="已执行。")


class FixedRouter:
    def __init__(self, route: RouteResult) -> None:
        self.route_result = route

    def route(self, text: str) -> RouteResult:
        return self.route_result


def test_desktop_session_uses_local_router_and_registry() -> None:
    registry = SkillRegistry(
        [TimeSkill(clock=lambda: datetime(2026, 3, 21, 9, 8, 7))]
    )
    router = RuleRouter(registry, RouterSettings())

    response = DesktopSession(router, registry).process("现在几点")

    assert response.success is True
    assert response.route.skill_name == "time_skill"
    assert "09:08:07" in response.message


def test_desktop_session_preserves_safety_confirmation() -> None:
    registry = SkillRegistry(
        [HighRiskSkill()],
        safety_guard=SafetyGuard(SafetySettings()),
    )
    route = RouteResult(
        status="matched",
        user_input="危险测试",
        skill_name="high_risk_test",
        confidence=1.0,
    )
    session = DesktopSession(FixedRouter(route), registry)

    first = session.process("危险测试")
    confirmed = session.execute_route(route, confirmed=True)

    assert first.requires_confirmation is True
    assert first.success is False
    assert confirmed.success is True


def test_desktop_session_returns_unmatched_message_without_execution() -> None:
    route = RouteResult(
        status="unmatched", user_input="未知", message="暂时无法识别该指令。"
    )
    response = DesktopSession(FixedRouter(route), SkillRegistry()).process("未知")

    assert response.success is False
    assert response.result is None
    assert response.message == "暂时无法识别该指令。"
