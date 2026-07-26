"""UI-neutral command session for the desktop application."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Protocol

from loguru import logger

from jarvis.models import RouteResult, SkillResult
from jarvis.skills.registry import SkillRegistry


class RouterLike(Protocol):
    def route(self, text: str) -> RouteResult: ...


@dataclass(frozen=True)
class DesktopResponse:
    message: str
    success: bool
    route: RouteResult
    result: SkillResult | None = None

    @property
    def requires_confirmation(self) -> bool:
        return bool(self.result and self.result.requires_confirmation)


class DesktopSession:
    """Route and execute commands through the same gateway as the CLI."""

    def __init__(self, router: RouterLike, registry: SkillRegistry) -> None:
        self._router = router
        self._registry = registry

    def process(self, text: str) -> DesktopResponse:
        started_at = perf_counter()
        route = self._router.route(text)
        logger.info(
            "desktop route status={} source={} skill={} confidence={:.2f} llm_called={}",
            route.status,
            route.source,
            route.skill_name or "none",
            route.confidence,
            route.llm_called,
        )
        if route.status == "chat":
            return DesktopResponse(
                message=route.reply or route.message,
                success=True,
                route=route,
            )
        if route.status != "matched" or route.skill_name is None:
            return DesktopResponse(
                message=route.message,
                success=False,
                route=route,
            )
        response = self.execute_route(route)
        logger.info(
            "desktop skill={} success={} elapsed_ms={:.2f}",
            route.skill_name,
            response.success,
            (perf_counter() - started_at) * 1000,
        )
        return response

    def execute_route(
        self, route: RouteResult, *, confirmed: bool = False
    ) -> DesktopResponse:
        if route.status != "matched" or route.skill_name is None:
            return DesktopResponse(
                message="该路由不能执行。", success=False, route=route
            )
        result = self._registry.execute(
            route.skill_name,
            route.user_input,
            confirmed=confirmed,
            **route.parameters,
        )
        return DesktopResponse(
            message=result.message,
            success=result.success,
            route=route,
            result=result,
        )
