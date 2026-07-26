"""Interactive text and push-to-talk interface."""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import Protocol

from loguru import logger

from jarvis.models import RouteResult, SkillResult, SpeechTranscription
from jarvis.skills.registry import SkillRegistry
from jarvis.speech.errors import SpeechError, TextToSpeechError

InputFunction = Callable[[str], str]
OutputFunction = Callable[[str], None]

_EXIT_COMMANDS = frozenset({"退出", "exit", "quit", "q"})
_VOICE_COMMANDS = frozenset({"/voice", "voice", "语音"})


class RouterLike(Protocol):
    def route(self, text: str) -> RouteResult: ...


class VoiceInputLike(Protocol):
    def capture_once(
        self,
        wait_for_stop: Callable[[], None],
        on_transcribing: Callable[[], None] | None = None,
    ) -> SpeechTranscription: ...


class TextToSpeechLike(Protocol):
    def speak(self, text: str) -> None: ...


class JarvisCLI:
    """Read commands, route them, and present standard skill results."""

    def __init__(
        self,
        router: RouterLike,
        registry: SkillRegistry,
        input_function: InputFunction = input,
        output_function: OutputFunction = print,
        voice_input: VoiceInputLike | None = None,
        text_to_speech: TextToSpeechLike | None = None,
    ) -> None:
        self._router = router
        self._registry = registry
        self._input = input_function
        self._output = output_function
        self._voice_input = voice_input
        self._text_to_speech = text_to_speech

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
            if normalized_input.casefold() in _VOICE_COMMANDS:
                self._handle_voice_input()
                continue

            self.handle_input(user_input)

    def _handle_voice_input(self) -> None:
        if self._voice_input is None:
            self._reply("语音输入未启用，已继续使用文字模式。")
            return
        self._output("Jarvis：录音已开始，请说话。")

        def wait_for_stop() -> None:
            self._input("按 Enter 停止录音 > ")

        try:
            transcription = self._voice_input.capture_once(
                wait_for_stop,
                on_transcribing=lambda: self._output(
                    "Jarvis：录音已结束，正在转写，请稍候……"
                ),
            )
        except SpeechError as exc:
            logger.warning("voice input status=failed error_type={}", type(exc).__name__)
            self._reply(f"{exc} 已回退到文字模式。")
            return
        except Exception:
            logger.exception("语音输入发生未预期错误")
            self._reply("语音输入失败，已回退到文字模式。")
            return

        logger.info(
            "voice input status=success duration_seconds={:.2f} language={} probability={:.2f}",
            transcription.duration_seconds,
            transcription.language,
            transcription.language_probability,
        )
        self._output(f"Jarvis 识别：{transcription.text}")
        self.handle_input(transcription.text)

    def _reply(self, message: str) -> None:
        self._output(f"Jarvis：{message}")
        if self._text_to_speech is None:
            return
        try:
            self._text_to_speech.speak(message)
        except TextToSpeechError:
            logger.exception("TTS 播放失败")
            self._output("Jarvis：语音播报失败，已保留文字结果。")
        except Exception:
            logger.exception("TTS 发生未预期错误")
            self._output("Jarvis：语音播报失败，已保留文字结果。")

    def handle_input(self, user_input: str) -> None:
        try:
            route = self._router.route(user_input)
        except Exception:  # Keep a faulty matcher from terminating the interactive loop.
            logger.exception("意图路由失败")
            self._reply("无法处理该指令，请查看日志。")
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
            self._reply(route.reply or route.message)
            return

        if route.status != "matched" or route.skill_name is None:
            self._reply(route.message)
            return

        execution = self._execute(route)
        if execution is None:
            return
        result, elapsed_ms = execution

        if result.requires_confirmation:
            self._reply(result.message)
            try:
                confirmation = self._input("输入“确认执行”继续，其他内容取消 > ")
            except (EOFError, KeyboardInterrupt):
                confirmation = ""
            if confirmation.strip() != "确认执行":
                logger.info("skill={} confirmation=cancelled", route.skill_name)
                self._reply("操作已取消。")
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
        self._reply(result.message)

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
            self._reply("执行失败，请查看日志。")
            return None
        return result, (perf_counter() - started_at) * 1000
