"""Typed repositories for local persistence."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from jarvis.models import ConversationMessage, TodoItem
from jarvis.storage.database import Database


class ConversationRepository:
    """Store only LLM conversation turns in local SQLite."""

    def __init__(self, database: Database) -> None:
        self._database = database
        self._database.initialize()

    def add(self, role: str, content: str) -> ConversationMessage:
        if role not in {"user", "assistant"}:
            raise ValueError("对话角色必须是 user 或 assistant")
        normalized_content = content.strip()
        if not 1 <= len(normalized_content) <= 20_000:
            raise ValueError("对话内容长度必须在 1 到 20000 个字符之间")
        created_at = datetime.now().astimezone().isoformat()
        with self._database.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO conversation_messages(role, content, created_at) VALUES (?, ?, ?)",
                (role, normalized_content, created_at),
            )
            row = connection.execute(
                "SELECT * FROM conversation_messages WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        if row is None:
            raise RuntimeError("对话写入后无法读取")
        return ConversationMessage.model_validate(dict(row))

    def recent(self, limit: int) -> list[ConversationMessage]:
        if limit <= 0:
            return []
        with self._database.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM conversation_messages
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            ConversationMessage.model_validate(dict(row)) for row in reversed(rows)
        ]


class TodoRepository:
    """Persist todos with parameterized SQLite statements."""

    def __init__(self, database: Database) -> None:
        self._database = database
        self._database.initialize()

    @staticmethod
    def _to_item(row: sqlite3.Row) -> TodoItem:
        return TodoItem.model_validate(dict(row))

    def add(self, title: str, due_date: date | None = None) -> TodoItem:
        normalized_title = title.strip()
        if not 1 <= len(normalized_title) <= 500:
            raise ValueError("待办内容长度必须在 1 到 500 个字符之间")

        created_at = datetime.now().astimezone().isoformat()
        with self._database.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO todos(title, due_date, created_at) VALUES (?, ?, ?)",
                (
                    normalized_title,
                    due_date.isoformat() if due_date else None,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM todos WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        if row is None:
            raise RuntimeError("待办创建后无法读取")
        return self._to_item(row)

    def list_pending(self, due_date: date | None = None) -> list[TodoItem]:
        query = "SELECT * FROM todos WHERE completed_at IS NULL"
        parameters: tuple[str, ...] = ()
        if due_date is not None:
            query += " AND due_date = ?"
            parameters = (due_date.isoformat(),)
        query += " ORDER BY due_date IS NULL, due_date, id"

        with self._database.connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._to_item(row) for row in rows]

    def complete(self, identifier: str) -> TodoItem | None:
        item = self._find_pending(identifier)
        if item is None:
            return None

        completed_at = datetime.now().astimezone().isoformat()
        with self._database.connect() as connection:
            connection.execute(
                "UPDATE todos SET completed_at = ? WHERE id = ?",
                (completed_at, item.id),
            )
            row = connection.execute(
                "SELECT * FROM todos WHERE id = ?", (item.id,)
            ).fetchone()
        return self._to_item(row) if row else None

    def delete(self, identifier: str) -> TodoItem | None:
        item = self._find_pending(identifier)
        if item is None:
            return None
        with self._database.connect() as connection:
            connection.execute("DELETE FROM todos WHERE id = ?", (item.id,))
        return item

    def _find_pending(self, identifier: str) -> TodoItem | None:
        normalized_identifier = identifier.strip()
        if not normalized_identifier:
            return None

        with self._database.connect() as connection:
            if normalized_identifier.isdigit():
                row = connection.execute(
                    "SELECT * FROM todos WHERE id = ? AND completed_at IS NULL",
                    (int(normalized_identifier),),
                ).fetchone()
            else:
                row = connection.execute(
                    """
                    SELECT * FROM todos
                    WHERE completed_at IS NULL AND title LIKE ?
                    ORDER BY id DESC LIMIT 1
                    """,
                    (f"%{normalized_identifier}%",),
                ).fetchone()
        return self._to_item(row) if row else None
