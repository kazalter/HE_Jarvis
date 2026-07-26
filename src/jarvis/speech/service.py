"""One-shot push-to-talk voice input orchestration."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Protocol

import numpy as np

from jarvis.models import SpeechTranscription
from jarvis.speech.errors import AudioCaptureError, SpeechError, TranscriptionError


class RecorderLike(Protocol):
    def start(self) -> None: ...

    def stop(self) -> np.ndarray: ...

    def cancel(self) -> None: ...


class TranscriberLike(Protocol):
    def transcribe(self, audio: np.ndarray) -> SpeechTranscription: ...


class VoiceInputService:
    """Record once while warming the model, then transcribe exactly once."""

    def __init__(self, recorder: RecorderLike, transcriber: TranscriberLike) -> None:
        self._recorder = recorder
        self._transcriber = transcriber
        self._prepare_thread: threading.Thread | None = None
        self._prepare_error: Exception | None = None
        self._prepared = False
        self._prepare_lock = threading.Lock()

    def _start_prepare(self) -> None:
        prepare = getattr(self._transcriber, "prepare", None)
        if not callable(prepare):
            self._prepared = True
            return
        with self._prepare_lock:
            if self._prepared or (
                self._prepare_thread is not None and self._prepare_thread.is_alive()
            ):
                return
            self._prepare_error = None

            def worker() -> None:
                try:
                    prepare()
                    self._prepared = True
                except Exception as exc:  # Propagated on the main thread after recording.
                    self._prepare_error = exc

            self._prepare_thread = threading.Thread(
                target=worker,
                name="jarvis-whisper-prepare",
                daemon=True,
            )
            self._prepare_thread.start()

    def _wait_for_prepare(self) -> None:
        thread = self._prepare_thread
        if thread is not None:
            thread.join()
        with self._prepare_lock:
            error = self._prepare_error
            self._prepare_thread = None
            self._prepare_error = None
        if error is None:
            return
        if isinstance(error, SpeechError):
            raise error
        raise TranscriptionError("Whisper 模型准备失败，未执行任何指令。") from error

    def capture_once(
        self,
        wait_for_stop: Callable[[], None],
        on_transcribing: Callable[[], None] | None = None,
    ) -> SpeechTranscription:
        self._recorder.start()
        self._start_prepare()
        try:
            wait_for_stop()
        except (EOFError, KeyboardInterrupt) as exc:
            self._recorder.cancel()
            raise AudioCaptureError("录音已取消，继续使用文字模式。") from exc
        except Exception:
            self._recorder.cancel()
            raise
        audio = self._recorder.stop()
        if on_transcribing is not None:
            on_transcribing()
        self._wait_for_prepare()
        return self._transcriber.transcribe(audio)
