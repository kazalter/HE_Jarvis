from pathlib import Path

from jarvis.agent.context_manager import ContextManager
from jarvis.storage.database import Database
from jarvis.storage.repositories import ConversationRepository


def test_context_uses_only_configured_recent_turns(tmp_path: Path) -> None:
    repository = ConversationRepository(Database(tmp_path / "jarvis.db"))
    repository.add("user", "old question")
    repository.add("assistant", "old answer")
    repository.add("user", "recent question")
    repository.add("assistant", "recent answer")
    manager = ContextManager(repository, history_turns=1, max_input_tokens=2000)

    messages = manager.build_messages("system prompt", "current question")

    assert [message.content for message in messages] == [
        "system prompt",
        "recent question",
        "recent answer",
        "current question",
    ]


def test_context_drops_history_outside_character_budget(tmp_path: Path) -> None:
    repository = ConversationRepository(Database(tmp_path / "jarvis.db"))
    repository.add("user", "x" * 30)
    repository.add("assistant", "y" * 30)
    manager = ContextManager(repository, history_turns=2, max_input_tokens=10)

    messages = manager.build_messages("system", "current")

    assert [message.role for message in messages] == ["system", "user"]


def test_record_chat_persists_user_and_assistant(tmp_path: Path) -> None:
    repository = ConversationRepository(Database(tmp_path / "jarvis.db"))
    manager = ContextManager(repository, history_turns=2, max_input_tokens=2000)

    manager.record_chat("question", "answer")

    assert [(item.role, item.content) for item in repository.recent(2)] == [
        ("user", "question"),
        ("assistant", "answer"),
    ]
