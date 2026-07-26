"""Interactive text interface for the local-first application."""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import Protocol

from loguru import logger

from jarvis.models import RouteResult, SkillResult
from jarvis.skills.registry import SkillRegistry

InputFunction = Callable[[str], str]
OutputFunction = Callable[[str], None]

_EXIT_COMMANDS = frozenset({"退出", "exit", "quit", "q"})


class RouterLike(Protocol):
    def route(self, text: str) -> RouteResult: ...


class JarvisCLI:
    """Read commands, route them, and present standard skill results."""

    def __init__(
        self,
        router: RouterLike,
        registry: SkillRegistry,
        input_function: InputFunction = input,
        output_function: OutputFunction = print,
    ) -> None:
        self._router = router
        self._registry = registry
        self._input = input_function
        self._output = output_function

    def run(self) -> None:
        self._output("Jarvis Desktop Agent 已启动。输入“退出”结束程序。")
        while True:
            try:
                user_input = self._input("Jarvis > ")
            except (EOFError, KeyboardInterrupt):
                self._output("\nJarvis：已安全退出。")
                return

            normalized_input = user_input.strip()
            if normalized_input.lower() in _EXIT_COMMANDS:
                self._output("Jarvis：再见。")
                return

            self.handle_input(user_input)

    def handle_input(self, user_input: str) -> None:
        try:
            route = self._router.route(user_input)
        except Exception:  # Keep a faulty matcher from terminating the interactive loop.
            logger.exception("意图路由失败")
            self._output("Jarvis：无法处理该指令，请查看日志。")
            return

        logger.info(
            "route status={} source={} skill={} confidence={:.2f} llm_called={} input_tokens={} output_tokens={}",
            route.status,
            route.source,
            route.skill_name or "none",
            route.confidence,
            route.llm_called,
            route.token_usage.input_tokens,
            route.token_usage.output_tokens,
        )

        if route.status == "chat":
            self._output(f"Jarvis：{route.reply or route.message}")
            return

        if route.status != "matched" or route.skill_name is None:
            self._output(f"Jarvis：{route.message}")
            return

        execution = self._execute(route)
        if execution is None:
            return
        result, elapsed_ms = execution

        if result.requires_confirmation:
            self._output(f"Jarvis：{result.message}")
            try:
                confirmation = self._input("输入“确认执行”继续，其他内容取消 > ")
            except (EOFError, KeyboardInterrupt):
                confirmation = ""
            if confirmation.strip() != "确认执行":
                logger.info("skill={} confirmation=cancelled", route.skill_name)
                self._output("Jarvis：操作已取消。")
                return
            execution = self._execute(route, confirmed=True)
            if execution is None:
                return
            result, elapsed_ms = execution

        logger.info(
            "skill={} success={} elapsed_ms={:.2f} llm_called={}",
            route.skill_name,
            result.success,
            elapsed_ms,
            route.llm_called,
        )
        self._output(f"Jarvis：{result.message}")

    def _execute(
        self, route: RouteResult, confirmed: bool = False
    ) -> tuple[SkillResult, float] | None:
        if route.skill_name is None:
            return None
        started_at = perf_counter()
        try:
            result = self._registry.execute(
                route.skill_name,
                route.user_input,
                confirmed=confirmed,
                **route.parameters,
            )
        except Exception:  # The CLI is the final boundary that keeps one failure isolated.
            elapsed_ms = (perf_counter() - started_at) * 1000
            logger.exception(
                "skill={} success=false elapsed_ms={:.2f}",
                route.skill_name,
                elapsed_ms,
            )
            self._output("Jarvis：执行失败，请查看日志。")
            return None
        return result, (perf_counter() - started_at) * 1000
