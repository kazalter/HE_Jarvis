"""Application composition root."""

from dataclasses import dataclass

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
from jarvis.skills.data_skill import DataSkill
from jarvis.skills.file_skill import FileSkill
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.system_skill import SystemSkill
from jarvis.skills.time_skill import TimeSkill
from jarvis.skills.todo_skill import TodoSkill
from jarvis.skills.web_skill import WebSkill
from jarvis.speech.recorder import AudioRecorder
from jarvis.speech.service import VoiceInputService
from jarvis.speech.stt import FasterWhisperSTT
from jarvis.speech.tts import WindowsSapiTTS
from jarvis.storage.database import Database
from jarvis.storage.repositories import ConversationRepository, TodoRepository
from jarvis.utils.logging import configure_logging
from jarvis.utils.paths import build_allowed_directories


@dataclass(frozen=True)
class JarvisRuntime:
    """Shared runtime used by both CLI and desktop interfaces."""

    settings: Settings
    registry: SkillRegistry
    router: IntentRouter
    voice_input: VoiceInputService | None
    text_to_speech: WindowsSapiTTS | None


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
    if settings.data.enabled:
        skills.append(
            DataSkill(
                allowed_directories,
                resolve_project_path(settings.data.output_directory),
                max_file_size_mb=settings.data.max_file_size_mb,
                max_rows=settings.data.max_rows,
                max_columns=settings.data.max_columns,
                max_group_results=settings.data.max_group_results,
            )
        )
    return SkillRegistry(skills, safety_guard=SafetyGuard(settings.safety))


def build_voice_input(settings: Settings) -> VoiceInputService | None:
    """Build lazy push-to-talk components only when voice input is enabled."""

    if not settings.speech.enabled:
        return None
    recorder = AudioRecorder(
        sample_rate=settings.speech.sample_rate,
        channels=settings.speech.channels,
        min_seconds=settings.speech.min_recording_seconds,
        max_seconds=settings.speech.max_recording_seconds,
        device=settings.speech.microphone_device,
    )
    transcriber = FasterWhisperSTT(
        model_name=settings.speech.whisper_model,
        device=settings.speech.device,
        compute_type=settings.speech.compute_type,
        language=settings.speech.language,
        sample_rate=settings.speech.sample_rate,
        model_directory=resolve_project_path(settings.speech.model_directory),
        min_language_probability=settings.speech.min_language_probability,
        min_average_log_probability=settings.speech.min_average_log_probability,
        beam_size=settings.speech.beam_size,
        hotwords=settings.speech.hotwords,
        vad_min_silence_ms=settings.speech.vad_min_silence_ms,
    )
    return VoiceInputService(recorder, transcriber)


def build_text_to_speech(settings: Settings) -> WindowsSapiTTS | None:
    """Build optional Windows SAPI output."""

    if not settings.tts.enabled:
        return None
    return WindowsSapiTTS(rate=settings.tts.rate, volume=settings.tts.volume)


def build_runtime(settings: Settings | None = None) -> JarvisRuntime:
    """Build one local-first runtime for any user interface."""

    runtime_settings = settings or load_settings()
    configure_logging(runtime_settings.logging)
    database = Database(resolve_project_path(runtime_settings.paths.database))
    registry = build_registry(runtime_settings, database=database)
    rule_router = RuleRouter(registry, runtime_settings.router)

    provider = None
    unavailable_reason: str | None = None
    try:
        provider = create_llm_provider(runtime_settings.llm)
    except LLMConfigurationError as exc:
        unavailable_reason = f"LLM 配置错误：{exc}"
        logger.warning(
            "llm configuration status=invalid provider={}",
            runtime_settings.llm.provider,
        )

    llm_router = None
    if provider is not None:
        context_manager = ContextManager(
            ConversationRepository(database),
            history_turns=runtime_settings.llm.history_turns,
            max_input_tokens=runtime_settings.llm.max_input_tokens,
        )
        llm_router = LLMRouter(
            provider, registry, runtime_settings.llm, context_manager
        )

    router = IntentRouter(
        rule_router,
        llm_router,
        allow_llm_fallback=runtime_settings.router.allow_llm_fallback,
        llm_unavailable_reason=unavailable_reason,
    )
    return JarvisRuntime(
        settings=runtime_settings,
        registry=registry,
        router=router,
        voice_input=build_voice_input(runtime_settings),
        text_to_speech=build_text_to_speech(runtime_settings),
    )


def build_cli() -> JarvisCLI:
    """Build the interactive CLI from the shared runtime."""

    runtime = build_runtime()
    return JarvisCLI(
        runtime.router,
        runtime.registry,
        voice_input=runtime.voice_input,
        text_to_speech=runtime.text_to_speech,
    )


def main() -> None:
    """Start the interactive CLI."""

    build_cli().run()


if __name__ == "__main__":
    main()
