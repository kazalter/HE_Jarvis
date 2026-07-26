"""Local-first routing with an optional LLM fallback."""

from jarvis.models import RouteResult
from jarvis.router.llm_router import LLMRouter
from jarvis.router.rule_router import RuleRouter


class IntentRouter:
    def __init__(
        self,
        rule_router: RuleRouter,
        llm_router: LLMRouter | None,
        allow_llm_fallback: bool,
        llm_unavailable_reason: str | None = None,
    ) -> None:
        self._rule_router = rule_router
        self._llm_router = llm_router
        self._allow_llm_fallback = allow_llm_fallback
        self._llm_unavailable_reason = llm_unavailable_reason

    def route(self, text: str) -> RouteResult:
        local_result = self._rule_router.route(text)
        if local_result.status != "unmatched" or not self._allow_llm_fallback:
            return local_result
        if self._llm_router is not None:
            return self._llm_router.route(local_result.user_input)
        if self._llm_unavailable_reason:
            return RouteResult(
                status="error",
                user_input=local_result.user_input,
                message=self._llm_unavailable_reason,
            )
        return local_result
