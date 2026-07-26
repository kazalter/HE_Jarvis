import threading

import numpy as np
import pytest

from jarvis.models import SpeechTranscription
from jarvis.speech.errors import AudioCaptureError
from jarvis.speech.service import VoiceInputService


class FakeRecorder:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.cancelled = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> np.ndarray:
        self.stopped = True
        return np.ones(1600, dtype=np.float32)

    def cancel(self) -> None:
        self.cancelled = True


class FakeTranscriber:
    def transcribe(self, audio: np.ndarray) -> SpeechTranscription:
        assert audio.shape == (1600,)
        return SpeechTranscription(
            text="现在几点",
            language="zh",
            language_probability=0.9,
            duration_seconds=0.1,
        )


def test_voice_service_records_then_transcribes_once() -> None:
    recorder = FakeRecorder()
    service = VoiceInputService(recorder, FakeTranscriber())
    stopped: list[bool] = []

    result = service.capture_once(lambda: stopped.append(True))

    assert result.text == "现在几点"
    assert recorder.started is True
    assert recorder.stopped is True
    assert stopped == [True]


def test_voice_service_prepares_model_while_recording() -> None:
    recorder = FakeRecorder()
    prepared = threading.Event()
    events: list[str] = []

    class PreparingTranscriber(FakeTranscriber):
        def prepare(self) -> None:
            events.append("prepare")
            prepared.set()

    service = VoiceInputService(recorder, PreparingTranscriber())

    def wait_for_stop() -> None:
        assert prepared.wait(timeout=1)
        events.append("stop_requested")

    result = service.capture_once(
        wait_for_stop,
        on_transcribing=lambda: events.append("transcribing"),
    )

    assert result.text == "现在几点"
    assert events == ["prepare", "stop_requested", "transcribing"]


def test_voice_service_cancels_on_keyboard_interrupt() -> None:
    recorder = FakeRecorder()
    service = VoiceInputService(recorder, FakeTranscriber())

    def interrupt() -> None:
        raise KeyboardInterrupt

    with pytest.raises(AudioCaptureError, match="取消"):
        service.capture_once(interrupt)
    assert recorder.cancelled is True
