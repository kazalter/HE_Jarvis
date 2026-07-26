"""One-shot push-to-talk voice input orchestration."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import numpy as np

from jarvis.models import SpeechTranscription
from jarvis.speech.errors import AudioCaptureError


class RecorderLike(Protocol):
    def start(self) -> None: ...

    def stop(self) -> np.ndarray: ...

    def cancel(self) -> None: ...


class TranscriberLike(Protocol):
    def transcribe(self, audio: np.ndarray) -> SpeechTranscription: ...


class VoiceInputService:
    """Record until the caller signals stop, then transcribe exactly once."""

    def __init__(self, recorder: RecorderLike, transcriber: TranscriberLike) -> None:
        self._recorder = recorder
        self._transcriber = transcriber

    def capture_once(self, wait_for_stop: Callable[[], None]) -> SpeechTranscription:
        self._recorder.start()
        try:
            wait_for_stop()
        except (EOFError, KeyboardInterrupt) as exc:
            self._recorder.cancel()
            raise AudioCaptureError("录音已取消，继续使用文字模式。") from exc
        except Exception:
            self._recorder.cancel()
            raise
        audio = self._recorder.stop()
        return self._transcriber.transcribe(audio)
