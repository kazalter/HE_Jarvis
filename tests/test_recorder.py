from typing import Any

import numpy as np
import pytest

from jarvis.speech.errors import AudioCaptureError
from jarvis.speech.recorder import AudioRecorder


class FakeStream:
    def __init__(self, callback: Any, fail_start: bool = False) -> None:
        self.callback = callback
        self.fail_start = fail_start
        self.started = False
        self.stopped = False
        self.closed = False

    def start(self) -> None:
        if self.fail_start:
            raise RuntimeError("no microphone")
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True


class FakeBackend:
    def __init__(self, fail_start: bool = False) -> None:
        self.fail_start = fail_start
        self.stream: FakeStream | None = None
        self.arguments: dict[str, Any] = {}

    def InputStream(self, **kwargs: Any) -> FakeStream:
        self.arguments = kwargs
        self.stream = FakeStream(kwargs["callback"], fail_start=self.fail_start)
        return self.stream


def test_recorder_captures_mono_audio_in_memory() -> None:
    backend = FakeBackend()
    recorder = AudioRecorder(
        sample_rate=100,
        channels=1,
        min_seconds=0.1,
        max_seconds=1.0,
        backend=backend,
    )

    recorder.start()
    assert backend.stream is not None
    backend.stream.callback(np.ones((20, 1), dtype=np.float32), 20, None, None)
    audio = recorder.stop()

    assert audio.dtype == np.float32
    assert audio.shape == (20,)
    assert backend.stream.stopped is True
    assert backend.stream.closed is True


def test_recorder_enforces_maximum_duration() -> None:
    backend = FakeBackend()
    recorder = AudioRecorder(100, 1, 0.1, 0.5, backend=backend)
    recorder.start()
    assert backend.stream is not None
    backend.stream.callback(np.ones((80, 1), dtype=np.float32), 80, None, None)

    assert recorder.stop().shape == (50,)


def test_short_recording_is_rejected() -> None:
    backend = FakeBackend()
    recorder = AudioRecorder(100, 1, 0.5, 1.0, backend=backend)
    recorder.start()
    assert backend.stream is not None
    backend.stream.callback(np.ones((10, 1), dtype=np.float32), 10, None, None)

    with pytest.raises(AudioCaptureError, match="太短"):
        recorder.stop()


def test_microphone_start_failure_becomes_recoverable_error() -> None:
    recorder = AudioRecorder(100, 1, 0.1, 1.0, backend=FakeBackend(fail_start=True))

    with pytest.raises(AudioCaptureError, match="麦克风"):
        recorder.start()
