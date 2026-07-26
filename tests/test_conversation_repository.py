from pathlib import Path

import pytest

from jarvis.storage.database import Database
from jarvis.storage.repositories import ConversationRepository


def test_conversation_repository_returns_recent_messages_in_order(
    tmp_path: Path,
) -> None:
    repository = ConversationRepository(Database(tmp_path / "jarvis.db"))
    repository.add("user", "one")
    repository.add("assistant", "two")
    repository.add("user", "three")

    recent = repository.recent(2)

    assert [item.content for item in recent] == ["two", "three"]


def test_conversation_repository_rejects_invalid_role(tmp_path: Path) -> None:
    repository = ConversationRepository(Database(tmp_path / "jarvis.db"))

    with pytest.raises(ValueError, match="角色"):
        repository.add("system", "not allowed")
