from datetime import datetime
from typing import Any

from jarvis.cli import JarvisCLI
from jarvis.config import RouterSettings
from jarvis.models import RouteResult, SkillResult
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill


class ExplodingTimeSkill(TimeSkill):
    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        raise OSError("simulated failure")


class ExplodingRouter(RuleRouter):
    def __init__(self) -> None:
        pass

    def route(self, text: str) -> RouteResult:
        raise RuntimeError("simulated routing failure")


def build_test_cli(inputs: list[str], outputs: list[str]) -> JarvisCLI:
    commands = iter(inputs)
    registry = SkillRegistry(
        [TimeSkill(clock=lambda: datetime(2026, 3, 21, 10, 11, 12))]
    )
    router = RuleRouter(registry, RouterSettings())
    return JarvisCLI(
        router,
        registry,
        input_function=lambda _: next(commands),
        output_function=outputs.append,
    )


def test_cli_handles_time_date_invalid_and_exit() -> None:
    outputs: list[str] = []
    cli = build_test_cli(["现在几点", "今天几号", "", "退出"], outputs)

    cli.run()

    assert "Jarvis：现在是 10:11:12。" in outputs
    assert "Jarvis：今天是 2026年3月21日。" in outputs
    assert "Jarvis：请输入 1 到 2000 个字符的有效指令。" in outputs
    assert outputs[-1] == "Jarvis：再见。"


def test_cli_does_not_execute_unknown_command() -> None:
    outputs: list[str] = []
    cli = build_test_cli(["删除所有文件", "退出"], outputs)

    cli.run()

    assert "Jarvis：暂时无法识别该指令。" in outputs


def test_cli_isolates_unexpected_router_errors() -> None:
    outputs: list[str] = []
    registry = SkillRegistry()
    cli = JarvisCLI(ExplodingRouter(), registry, output_function=outputs.append)

    cli.handle_input("任意输入")

    assert outputs == ["Jarvis：无法处理该指令，请查看日志。"]


def test_cli_isolates_unexpected_skill_errors() -> None:
    outputs: list[str] = []
    registry = SkillRegistry([ExplodingTimeSkill()])
    cli = JarvisCLI(
        RuleRouter(registry, RouterSettings()),
        registry,
        output_function=outputs.append,
    )

    cli.handle_input("现在几点")

    assert outputs == ["Jarvis：执行失败，请查看日志。"]
