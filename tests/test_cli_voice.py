from collections.abc import Callable
from datetime import datetime

from jarvis.cli import JarvisCLI
from jarvis.config import RouterSettings
from jarvis.models import SpeechTranscription
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill
from jarvis.speech.errors import AudioCaptureError, TextToSpeechError


class FakeVoiceInput:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    def capture_once(
        self,
        wait_for_stop: Callable[[], None],
        on_transcribing: Callable[[], None] | None = None,
    ) -> SpeechTranscription:
        self.calls += 1
        wait_for_stop()
        if on_transcribing is not None:
            on_transcribing()
        if self.fail:
            raise AudioCaptureError("麦克风不可用。")
        return SpeechTranscription(
            text="现在几点",
            language="zh",
            language_probability=0.95,
            duration_seconds=1.0,
        )


class FakeTTS:
    def __init__(self, fail: bool = False) -> None:
        self.messages: list[str] = []
        self.fail = fail

    def speak(self, text: str) -> None:
        if self.fail:
            raise TextToSpeechError("simulated failure")
        self.messages.append(text)


def make_cli(
    inputs: list[str],
    outputs: list[str],
    voice: FakeVoiceInput | None,
    tts: FakeTTS | None = None,
) -> JarvisCLI:
    commands = iter(inputs)
    registry = SkillRegistry(
        [TimeSkill(clock=lambda: datetime(2026, 7, 27, 10, 11, 12))]
    )
    return JarvisCLI(
        RuleRouter(registry, RouterSettings()),
        registry,
        input_function=lambda _: next(commands),
        output_function=outputs.append,
        voice_input=voice,
        text_to_speech=tts,
    )


def test_cli_voice_command_transcribes_and_routes_locally() -> None:
    outputs: list[str] = []
    voice = FakeVoiceInput()
    cli = make_cli(["/voice", "", "退出"], outputs, voice)

    cli.run()

    assert voice.calls == 1
    assert "Jarvis：录音已结束，正在转写，请稍候……" in outputs
    assert "Jarvis 识别：现在几点" in outputs
    assert "Jarvis：现在是 10:11:12。" in outputs


def test_cli_microphone_failure_falls_back_to_text_mode() -> None:
    outputs: list[str] = []
    cli = make_cli(["voice", "", "现在几点", "退出"], outputs, FakeVoiceInput(fail=True))

    cli.run()

    assert any("回退到文字模式" in output for output in outputs)
    assert "Jarvis：现在是 10:11:12。" in outputs


def test_cli_reports_voice_disabled_without_exiting() -> None:
    outputs: list[str] = []
    cli = make_cli(["/voice", "现在几点", "退出"], outputs, None)

    cli.run()

    assert "Jarvis：语音输入未启用，已继续使用文字模式。" in outputs
    assert "Jarvis：现在是 10:11:12。" in outputs


def test_cli_tts_failure_preserves_text_reply() -> None:
    outputs: list[str] = []
    cli = make_cli([], outputs, None, FakeTTS(fail=True))

    cli.handle_input("现在几点")

    assert "Jarvis：现在是 10:11:12。" in outputs
    assert outputs[-1] == "Jarvis：语音播报失败，已保留文字结果。"


def test_cli_sends_final_reply_to_tts() -> None:
    outputs: list[str] = []
    tts = FakeTTS()
    cli = make_cli([], outputs, None, tts)

    cli.handle_input("现在几点")

    assert tts.messages == ["现在是 10:11:12。"]
