"""Natural-language todo operations backed by SQLite."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from jarvis.models import SkillMatch, SkillResult, TodoItem
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.base import BaseSkill
from jarvis.storage.repositories import TodoRepository


class TodoSkill(BaseSkill):
    name = "todo_skill"
    description = "新增、查看、完成或删除本地待办事项。"
    examples = ("添加待办：复习 SQL", "查看待办", "把复习 SQL 标记为完成")
    llm_parameters = {
        "operation": "add | list | complete | delete",
        "title": "todo text, required for add",
        "identifier": "todo id or title, required for complete/delete",
        "today_only": "optional boolean for list",
    }

    def __init__(
        self,
        repository: TodoRepository,
        today_provider: Callable[[], date] | None = None,
    ) -> None:
        self._repository = repository
        self._today = today_provider or date.today

    def match(self, text: str) -> SkillMatch:
        normalized = text.strip()
        add_match = re.fullmatch(
            r"^(?:添加|新增|创建)待办(?:事项)?\s*[:：]?\s*(.+?)[。]?$", normalized
        )
        if add_match:
            return self._match("add", title=add_match.group(1).strip())

        if re.fullmatch(r"^(?:查看|显示|列出)(?:今天的?)?待办(?:事项)?[。！？!?]?$", normalized):
            return self._match("list", today_only="今天" in normalized)

        complete_match = re.fullmatch(
            r"^(?:把)?\s*(.+?)\s*(?:标记为完成|设为完成)[。]?$", normalized
        ) or re.fullmatch(r"^完成待办\s*[:：]?\s*(.+?)[。]?$", normalized)
        if complete_match:
            return self._match("complete", identifier=complete_match.group(1).strip())

        delete_match = re.fullmatch(
            r"^删除待办(?:事项)?\s*[:：]?\s*(.+?)[。]?$", normalized
        )
        if delete_match:
            return self._match("delete", identifier=delete_match.group(1).strip())
        return SkillMatch(skill_name=self.name, confidence=0.0)

    def _match(self, operation: str, **parameters: Any) -> SkillMatch:
        return SkillMatch(
            skill_name=self.name,
            confidence=1.0,
            extracted_parameters={"operation": operation, **parameters},
        )

    def risk_level(self, text: str, **kwargs: Any) -> RiskLevel:
        operation = kwargs.get("operation")
        return RiskLevel.MEDIUM if operation in {"add", "complete", "delete"} else RiskLevel.LOW

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        parameters = kwargs or self.match(text).extracted_parameters
        operation = parameters.get("operation")

        if operation == "add":
            title = str(parameters.get("title") or "").strip()
            due_date = self._extract_due_date(title)
            try:
                item = self._repository.add(title, due_date=due_date)
            except ValueError as exc:
                return SkillResult(success=False, message=str(exc))
            due_message = f"，日期 {due_date.isoformat()}" if due_date else ""
            return SkillResult(
                success=True,
                message=f"已添加待办 #{item.id}：{item.title}{due_message}",
                data={"todo": item.model_dump(mode="json")},
            )

        if operation == "list":
            today_only = bool(parameters.get("today_only"))
            items = self._repository.list_pending(self._today() if today_only else None)
            if not items:
                scope = "今天" if today_only else "当前"
                return SkillResult(success=True, message=f"{scope}没有未完成待办。", data={"todos": []})
            summary = "；".join(f"#{item.id} {item.title}" for item in items[:10])
            return SkillResult(
                success=True,
                message=f"未完成待办：{summary}",
                data={"todos": [item.model_dump(mode="json") for item in items[:10]]},
            )

        identifier = str(parameters.get("identifier") or "").strip()
        if not identifier:
            return SkillResult(success=False, message="请提供待办编号或内容。")
        if operation == "complete":
            completed = self._repository.complete(identifier)
            if completed is None:
                return SkillResult(success=False, message=f"未找到待办：{identifier}")
            return SkillResult(
                success=True,
                message=f"已完成待办 #{completed.id}：{completed.title}",
                data={"todo": completed.model_dump(mode="json")},
            )
        if operation == "delete":
            deleted = self._repository.delete(identifier)
            if deleted is None:
                return SkillResult(success=False, message=f"未找到待办：{identifier}")
            return SkillResult(
                success=True,
                message=f"已删除待办 #{deleted.id}：{deleted.title}",
                data={"todo": deleted.model_dump(mode="json")},
            )
        return SkillResult(success=False, message="无法识别待办操作。")

    def _extract_due_date(self, title: str) -> date | None:
        if "今天" in title:
            return self._today()
        if "明天" in title:
            return self._today() + timedelta(days=1)
        return None
