import os
import time
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from jarvis.config import RouterSettings, Settings
from jarvis.desktop.app import JarvisDesktopWindow
from jarvis.desktop.hotkey import GlobalHotkeyThread
from jarvis.desktop.session import DesktopSession
from jarvis.models import SpeechTranscription
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.time_skill import TimeSkill


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def make_session() -> DesktopSession:
    registry = SkillRegistry(
        [TimeSkill(clock=lambda: datetime(2026, 3, 21, 9, 8, 7))]
    )
    return DesktopSession(RuleRouter(registry, RouterSettings()), registry)


def wait_until(qapp: QApplication, predicate: object, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if callable(predicate) and predicate():
            return
        time.sleep(0.01)
    raise AssertionError("Qt condition timed out")


def test_desktop_window_processes_command_without_bypassing_session(
    qapp: QApplication,
) -> None:
    window = JarvisDesktopWindow(Settings(), make_session())
    window.show()
    assert QApplication.instance().font().family() == "Microsoft YaHei"
    window.command_input.setText("现在几点")
    window.submit_current_text()

    wait_until(qapp, lambda: "09:08:07" in window.transcript.toPlainText())

    transcript = window.transcript.toPlainText()
    assert "你\n现在几点" in transcript
    assert "Jarvis\n现在是 09:08:07" in transcript
    window.set_tray_available(False)
    window.close()


def test_desktop_transcript_escapes_untrusted_html(qapp: QApplication) -> None:
    window = JarvisDesktopWindow(Settings(), make_session())

    window.append_message("Jarvis", "<script>alert('x')</script>")

    assert "<script>" in window.transcript.toPlainText()
    assert "alert('x')" in window.transcript.toPlainText()
    window.close()


class FakeVoiceInput:
    def capture_once(self, wait_for_stop: object, on_transcribing: object = None) -> SpeechTranscription:
        assert callable(wait_for_stop)
        wait_for_stop()
        if callable(on_transcribing):
            on_transcribing()
        return SpeechTranscription(
            text="现在几点",
            language="zh",
            language_probability=0.99,
            duration_seconds=1.0,
            average_log_probability=-0.1,
        )


def test_desktop_voice_button_is_one_shot_push_to_talk(qapp: QApplication) -> None:
    window = JarvisDesktopWindow(
        Settings(), make_session(), voice_input=FakeVoiceInput()
    )
    window.show()

    window.toggle_voice()
    assert "停止并识别" in window.voice_button.text()
    assert window.command_input.isEnabled() is False
    window.toggle_voice()

    wait_until(qapp, lambda: "你（语音）\n现在几点" in window.transcript.toPlainText())
    wait_until(qapp, lambda: "09:08:07" in window.transcript.toPlainText())
    assert window._voice_stop_event is None
    window.close()


def test_close_hides_window_when_tray_is_available(qapp: QApplication) -> None:
    window = JarvisDesktopWindow(Settings(), make_session())
    window.set_tray_available(True)
    window.show()

    window.close()
    qapp.processEvents()

    assert window.isVisible() is False
    window.set_tray_available(False)
    window.close()


class FakeHotkeyBackend:
    def __init__(self, register_result: bool = True) -> None:
        self.register_result = register_result
        self.unregistered = False
        self.stopped = False

    def register(self) -> bool:
        return self.register_result

    def events(self):
        yield True
        yield False

    def stop(self) -> None:
        self.stopped = True

    def unregister(self) -> None:
        self.unregistered = True


def test_global_hotkey_thread_emits_without_keyboard_hook(qapp: QApplication) -> None:
    backend = FakeHotkeyBackend()
    activations: list[bool] = []
    thread = GlobalHotkeyThread(lambda: backend)
    thread.activated.connect(lambda: activations.append(True))

    thread.start()
    assert thread.wait(2000) is True
    qapp.processEvents()

    assert activations == [True]
    assert backend.unregistered is True


def test_global_hotkey_reports_registration_conflict(qapp: QApplication) -> None:
    backend = FakeHotkeyBackend(register_result=False)
    errors: list[str] = []
    thread = GlobalHotkeyThread(lambda: backend)
    thread.failed.connect(errors.append)

    thread.start()
    assert thread.wait(2000) is True
    qapp.processEvents()

    assert errors and "占用" in errors[0]
