"""Lazy Faster Whisper speech-to-text adapter."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
from loguru import logger
from pydantic import ValidationError

from jarvis.models import SpeechTranscription
from jarvis.speech.errors import TranscriptionError
from jarvis.utils.nvidia import configure_cuda_dlls

ModelFactory = Callable[..., Any]
TextNormalizer = Callable[[str], str]


class FasterWhisperSTT:
    """Load a Whisper model on first use and return validated transcription text."""

    def __init__(
        self,
        model_name: str,
        device: str,
        compute_type: str,
        language: str,
        sample_rate: int,
        model_directory: Path,
        min_language_probability: float,
        min_average_log_probability: float,
        beam_size: int = 5,
        hotwords: list[str] | None = None,
        vad_min_silence_ms: int = 300,
        model_factory: ModelFactory | None = None,
        text_normalizer: TextNormalizer | None = None,
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._compute_type = compute_type
        self._language = language
        self._sample_rate = sample_rate
        self._model_directory = model_directory.expanduser().resolve()
        self._min_language_probability = min_language_probability
        self._min_average_log_probability = min_average_log_probability
        self._beam_size = beam_size
        self._hotwords = " ".join(hotwords or ()) or None
        self._vad_min_silence_ms = vad_min_silence_ms
        self._model_factory = model_factory
        self._text_normalizer = text_normalizer
        self._model: Any | None = None
        self._model_lock = threading.Lock()

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is not None:
                return self._model
            factory = self._model_factory
            if self._device in {"cuda", "auto"}:
                try:
                    configure_cuda_dlls()
                except RuntimeError as exc:
                    raise TranscriptionError(str(exc)) from exc
            if factory is None:
                try:
                    from faster_whisper import WhisperModel
                except (ImportError, OSError) as exc:
                    raise TranscriptionError(
                        "Faster Whisper 不可用，请重新运行 scripts\\setup.ps1。"
                    ) from exc
                factory = WhisperModel
            self._model_directory.mkdir(parents=True, exist_ok=True)
            started_at = perf_counter()
            try:
                model = factory(
                    self._model_name,
                    device=self._device,
                    compute_type=self._compute_type,
                    download_root=str(self._model_directory),
                )
            except Exception as exc:
                raise TranscriptionError(
                    "Whisper 模型加载失败，请检查模型和设备配置。"
                ) from exc
            self._model = model
            logger.info(
                "whisper model={} device={} load_seconds={:.2f}",
                Path(self._model_name).name,
                self._device,
                perf_counter() - started_at,
            )
            return model

    def prepare(self) -> None:
        """Load the model so recording time can overlap cold-start latency."""

        self._load_model()

    def _normalize_text(self, text: str, language: str) -> str:
        if not language.casefold().startswith("zh"):
            return text
        normalizer = self._text_normalizer
        if normalizer is None:
            try:
                from opencc import OpenCC
            except ImportError as exc:
                raise TranscriptionError(
                    "中文规范化组件不可用，请重新运行 scripts\\setup.ps1。"
                ) from exc
            normalizer = OpenCC("t2s").convert
            self._text_normalizer = normalizer
        return normalizer(text)

    def transcribe(self, audio: np.ndarray) -> SpeechTranscription:
        if audio.ndim != 1 or audio.size == 0:
            raise TranscriptionError("录音数据为空或格式无效。")
        model = self._load_model()
        started_at = perf_counter()
        try:
            segments_iterator, info = model.transcribe(
                audio,
                language=self._language or None,
                beam_size=self._beam_size,
                vad_filter=True,
                vad_parameters={
                    "min_silence_duration_ms": self._vad_min_silence_ms
                },
                hotwords=self._hotwords,
                condition_on_previous_text=False,
            )
            segments = list(segments_iterator)
        except Exception as exc:
            raise TranscriptionError("语音识别失败，未执行任何指令。") from exc

        logger.info(
            "whisper transcribe_seconds={:.2f} audio_seconds={:.2f}",
            perf_counter() - started_at,
            float(audio.size) / self._sample_rate,
        )
        text = "".join(str(segment.text) for segment in segments).strip()
        if not text:
            raise TranscriptionError("没有识别到有效语音，未执行任何指令。")
        language = str(getattr(info, "language", self._language) or "")
        text = self._normalize_text(text, language).strip()
        log_probabilities = [
            float(segment.avg_logprob)
            for segment in segments
            if getattr(segment, "avg_logprob", None) is not None
        ]
        average_log_probability = (
            sum(log_probabilities) / len(log_probabilities)
            if log_probabilities
            else None
        )
        if (
            average_log_probability is not None
            and average_log_probability < self._min_average_log_probability
        ):
            raise TranscriptionError("语音识别置信度过低，未执行任何指令。")

        language_probability = float(getattr(info, "language_probability", 1.0) or 0.0)
        if language_probability < self._min_language_probability:
            raise TranscriptionError("语音语言识别不确定，未执行任何指令。")
        try:
            return SpeechTranscription(
                text=text,
                language=language,
                language_probability=language_probability,
                duration_seconds=float(audio.size) / self._sample_rate,
                average_log_probability=average_log_probability,
            )
        except ValidationError as exc:
            raise TranscriptionError("语音转写结果不符合输入限制，未执行任何指令。") from exc
