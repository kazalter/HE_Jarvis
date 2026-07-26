from datetime import datetime

import pytest

from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill


def test_registry_registers_matches_and_executes_skill() -> None:
    skill = TimeSkill(clock=lambda: datetime(2026, 3, 21, 9, 8, 7))
    registry = SkillRegistry([skill])

    match = registry.best_match("现在几点")
    assert match is not None
    assert match.skill_name == "time_skill"
    assert match.confidence == 1.0

    result = registry.execute(
        match.skill_name, "现在几点", **match.extracted_parameters
    )
    assert result.success is True
    assert result.data["time"] == "09:08:07"


def test_registry_rejects_duplicate_skill_names() -> None:
    registry = SkillRegistry([TimeSkill()])

    with pytest.raises(ValueError, match="已注册"):
        registry.register(TimeSkill())


def test_registry_returns_no_match_for_empty_input() -> None:
    registry = SkillRegistry([TimeSkill()])

    assert registry.best_match("   ") is None
