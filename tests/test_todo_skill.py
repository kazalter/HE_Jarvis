from datetime import date
from pathlib import Path

from jarvis.safety.permissions import RiskLevel
from jarvis.skills.todo_skill import TodoSkill
from jarvis.storage.database import Database
from jarvis.storage.repositories import TodoRepository


def make_skill(tmp_path: Path) -> TodoSkill:
    repository = TodoRepository(Database(tmp_path / "jarvis.db"))
    return TodoSkill(repository, today_provider=lambda: date(2026, 7, 27))


def test_add_and_list_todo(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    match = skill.match("添加待办：明天下午复习 SQL")

    added = skill.execute("添加待办：明天下午复习 SQL", **match.extracted_parameters)
    listed = skill.execute("查看待办", operation="list", today_only=False)

    assert added.success is True
    assert added.data["todo"]["due_date"] == "2026-07-28"
    assert len(listed.data["todos"]) == 1
    assert skill.risk_level("添加待办", **match.extracted_parameters) is RiskLevel.MEDIUM


def test_complete_todo_by_title(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    skill.execute("ignored", operation="add", title="复习 SQL")
    match = skill.match("把复习 SQL 标记为完成")

    completed = skill.execute("把复习 SQL 标记为完成", **match.extracted_parameters)
    listed = skill.execute("查看待办", operation="list", today_only=False)

    assert completed.success is True
    assert listed.data["todos"] == []


def test_delete_todo(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    added = skill.execute("ignored", operation="add", title="临时任务")
    todo_id = added.data["todo"]["id"]

    deleted = skill.execute("ignored", operation="delete", identifier=str(todo_id))

    assert deleted.success is True
    assert deleted.data["todo"]["title"] == "临时任务"


def test_today_filter_only_returns_today_items(tmp_path: Path) -> None:
    skill = make_skill(tmp_path)
    skill.execute("ignored", operation="add", title="今天完成报告")
    skill.execute("ignored", operation="add", title="明天复习")

    result = skill.execute("查看今天的待办", operation="list", today_only=True)

    assert [item["title"] for item in result.data["todos"]] == ["今天完成报告"]
