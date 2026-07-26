"""Application composition root."""

from loguru import logger

from jarvis.agent.context_manager import ContextManager
from jarvis.cli import JarvisCLI
from jarvis.config import Settings, load_app_catalog, load_settings, resolve_project_path
from jarvis.llm.errors import LLMConfigurationError
from jarvis.llm.factory import create_llm_provider
from jarvis.router.intent_router import IntentRouter
from jarvis.router.llm_router import LLMRouter
from jarvis.router.rule_router import RuleRouter
from jarvis.safety.guard import SafetyGuard
from jarvis.skills.app_skill import AppSkill
from jarvis.skills.file_skill import FileSkill
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.system_skill import SystemSkill
from jarvis.skills.time_skill import TimeSkill
from jarvis.skills.todo_skill import TodoSkill
from jarvis.skills.web_skill import WebSkill
from jarvis.storage.database import Database
from jarvis.storage.repositories import ConversationRepository, TodoRepository
from jarvis.utils.logging import configure_logging
from jarvis.utils.paths import build_allowed_directories


def build_registry(
    settings: Settings, database: Database | None = None
) -> SkillRegistry:
    """Build all local skills and their safety gateway."""

    app_catalog = load_app_catalog(settings.paths.app_aliases_file)
    allowed_directories = build_allowed_directories(
        settings.paths.allowed_search_directories
    )
    local_database = database or Database(resolve_project_path(settings.paths.database))
    todo_repository = TodoRepository(local_database)

    skills = [
        AppSkill(app_catalog.apps),
        FileSkill(allowed_directories),
        SystemSkill(),
        TimeSkill(),
        WebSkill(
            search_url=settings.web.search_url,
            known_sites=settings.web.known_sites,
        ),
        TodoSkill(todo_repository),
    ]
    return SkillRegistry(skills, safety_guard=SafetyGuard(settings.safety))


def build_cli() -> JarvisCLI:
    """Build the local-first text application with optional LLM fallback."""

    settings = load_settings()
    configure_logging(settings.logging)
    database = Database(resolve_project_path(settings.paths.database))
    registry = build_registry(settings, database=database)
    rule_router = RuleRouter(registry, settings.router)

    provider = None
    unavailable_reason: str | None = None
    try:
        provider = create_llm_provider(settings.llm)
    except LLMConfigurationError as exc:
        unavailable_reason = f"LLM 配置错误：{exc}"
        logger.warning("llm configuration status=invalid provider={}", settings.llm.provider)

    llm_router = None
    if provider is not None:
        context_manager = ContextManager(
            ConversationRepository(database),
            history_turns=settings.llm.history_turns,
            max_input_tokens=settings.llm.max_input_tokens,
        )
        llm_router = LLMRouter(provider, registry, settings.llm, context_manager)

    router = IntentRouter(
        rule_router,
        llm_router,
        allow_llm_fallback=settings.router.allow_llm_fallback,
        llm_unavailable_reason=unavailable_reason,
    )
    return JarvisCLI(router, registry)


def main() -> None:
    """Start the interactive CLI."""

    build_cli().run()


if __name__ == "__main__":
    main()
