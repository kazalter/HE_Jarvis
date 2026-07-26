"""In-memory push-to-talk microphone recorder."""

from __future__ import annotations

import importlib
import threading
from typing import Any

import numpy as np
from loguru import logger

from jarvis.speech.errors import AudioCaptureError


class AudioRecorder:
    """Capture mono float32 audio in memory without writing recordings to disk."""

    def __init__(
        self,
        sample_rate: int,
        channels: int,
        min_seconds: float,
        max_seconds: float,
        device: int | str | None = None,
        backend: Any | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self._channels = channels
        self._min_samples = int(sample_rate * min_seconds)
        self._max_samples = int(sample_rate * max_seconds)
        self._device = device
        self._backend = backend
        self._stream: Any | None = None
        self._chunks: list[np.ndarray] = []
        self._recorded_samples = 0
        self._lock = threading.Lock()

    def _load_backend(self) -> Any:
        if self._backend is not None:
            return self._backend
        try:
            self._backend = importlib.import_module("sounddevice")
        except (ImportError, OSError) as exc:
            raise AudioCaptureError(
                "录音组件不可用，请重新运行 scripts\\setup.ps1。"
            ) from exc
        return self._backend

    def start(self) -> None:
        if self._stream is not None:
            raise AudioCaptureError("录音已经开始。")
        with self._lock:
            self._chunks.clear()
            self._recorded_samples = 0

        backend = self._load_backend()
        stream: Any | None = None
        try:
            stream = backend.InputStream(
                samplerate=self.sample_rate,
                channels=self._channels,
                dtype="float32",
                device=self._device,
                callback=self._capture_callback,
            )
            stream.start()
        except Exception as exc:  # Backend exceptions differ across PortAudio versions.
            if stream is not None:
                try:
                    stream.close()
                except (AttributeError, RuntimeError):
                    pass
            raise AudioCaptureError(
                "无法使用麦克风，请检查设备、权限和输入设备配置。"
            ) from exc
        self._stream = stream

    def _capture_callback(
        self,
        input_data: Any,
        frames: int,
        time_info: Any,
        status: Any,
    ) -> None:
        del frames, time_info
        if status:
            logger.warning("audio capture status={}", status)
        audio = np.asarray(input_data, dtype=np.float32)
        if audio.ndim == 2:
            audio = audio[:, 0]
        audio = audio.reshape(-1)

        with self._lock:
            remaining = self._max_samples - self._recorded_samples
            if remaining <= 0:
                return
            chunk = audio[:remaining].copy()
            self._chunks.append(chunk)
            self._recorded_samples += len(chunk)

    def stop(self) -> np.ndarray:
        stream = self._stream
        if stream is None:
            raise AudioCaptureError("录音尚未开始。")
        self._stream = None
        close_error: Exception | None = None
        try:
            stream.stop()
            stream.close()
        except Exception as exc:  # Convert backend-specific failures at the boundary.
            close_error = exc

        with self._lock:
            chunks = list(self._chunks)
            sample_count = self._recorded_samples
            self._chunks.clear()
            self._recorded_samples = 0
        if close_error is not None:
            raise AudioCaptureError("停止麦克风录音失败。") from close_error
        if sample_count < self._min_samples or not chunks:
            raise AudioCaptureError("录音时间太短，未执行任何指令。")
        return np.concatenate(chunks).astype(np.float32, copy=False)

    def cancel(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                logger.exception("取消录音时关闭麦克风失败")
        with self._lock:
            self._chunks.clear()
            self._recorded_samples = 0
