"""Bounded conversation context for LLM fallback calls."""

from __future__ import annotations

import sqlite3

from loguru import logger

from jarvis.models import ChatMessage
from jarvis.storage.repositories import ConversationRepository


class ContextManager:
    """Keep only recent necessary turns within an approximate token budget."""

    def __init__(
        self,
        repository: ConversationRepository | None,
        history_turns: int,
        max_input_tokens: int,
    ) -> None:
        self._repository = repository
        self._history_messages = history_turns * 2
        # A conservative mixed Chinese/English approximation without a model tokenizer.
        self._max_characters = max_input_tokens * 2

    def build_messages(self, system_prompt: str, user_input: str) -> list[ChatMessage]:
        system = ChatMessage(role="system", content=system_prompt)
        current = ChatMessage(role="user", content=user_input)
        base_characters = len(system_prompt) + len(user_input)
        remaining = max(0, self._max_characters - base_characters)

        history: list[ChatMessage] = []
        if self._repository is not None and self._history_messages > 0 and remaining > 0:
            recent = self._repository.recent(self._history_messages)
            for item in reversed(recent):
                if len(item.content) > remaining:
                    continue
                history.append(ChatMessage(role=item.role, content=item.content))
                remaining -= len(item.content)
            history.reverse()
        return [system, *history, current]

    def record_chat(self, user_input: str, assistant_reply: str) -> None:
        if self._repository is None:
            return
        try:
            self._repository.add("user", user_input)
            self._repository.add("assistant", assistant_reply)
        except (sqlite3.Error, ValueError, RuntimeError):
            logger.exception("对话上下文写入失败")
