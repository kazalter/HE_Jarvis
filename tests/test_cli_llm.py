from jarvis.cli import JarvisCLI
from jarvis.models import RouteResult, TokenUsage
from jarvis.skills.registry import SkillRegistry


class ChatRouter:
    def route(self, text: str) -> RouteResult:
        return RouteResult(
            status="chat",
            user_input=text,
            source="llm",
            llm_called=True,
            reply="结构化回答",
            token_usage=TokenUsage(input_tokens=10, output_tokens=4),
        )


def test_cli_displays_llm_chat_reply_without_skill_execution() -> None:
    outputs: list[str] = []
    cli = JarvisCLI(ChatRouter(), SkillRegistry(), output_function=outputs.append)

    cli.handle_input("普通问题")

    assert outputs == ["Jarvis：结构化回答"]
