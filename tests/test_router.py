from typing import Any

from jarvis.config import RouterSettings
from jarvis.models import SkillMatch, SkillResult
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.base import BaseSkill
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill


class MediumConfidenceSkill(BaseSkill):
    name = "medium_skill"
    description = "测试中等置信度路由。"
    examples = ("测试确认",)

    def match(self, text: str) -> SkillMatch:
        return SkillMatch(skill_name=self.name, confidence=0.6)

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        return SkillResult(success=True, message="ok")


def make_router(*skills: BaseSkill) -> RuleRouter:
    settings = RouterSettings(
        local_match_threshold=0.8,
        confirmation_threshold=0.5,
    )
    return RuleRouter(SkillRegistry(skills), settings)


def test_time_command_is_matched_locally() -> None:
    route = make_router(TimeSkill()).route("现在几点")

    assert route.status == "matched"
    assert route.skill_name == "time_skill"
    assert route.parameters == {"operation": "current_time"}


def test_unknown_command_is_not_executed() -> None:
    route = make_router(TimeSkill()).route("帮我写一首诗")

    assert route.status == "unmatched"
    assert route.skill_name is None


def test_empty_command_is_invalid() -> None:
    route = make_router(TimeSkill()).route("  ")

    assert route.status == "invalid"
    assert route.message == "请输入 1 到 2000 个字符的有效指令。"


def test_overlong_command_is_invalid() -> None:
    route = make_router(TimeSkill()).route("x" * 2001)

    assert route.status == "invalid"


def test_medium_confidence_requires_confirmation() -> None:
    route = make_router(MediumConfidenceSkill()).route("测试确认")

    assert route.status == "confirmation_required"
    assert route.requires_confirmation is True
