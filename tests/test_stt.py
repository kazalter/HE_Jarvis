from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from jarvis.speech.errors import TranscriptionError
from jarvis.speech.stt import FasterWhisperSTT


class FakeWhisperModel:
    def __init__(
        self,
        segments: list[Any],
        language_probability: float = 0.95,
    ) -> None:
        self._segments = segments
        self._info = SimpleNamespace(
            language="zh", language_probability=language_probability
        )
        self.calls: list[dict[str, Any]] = []

    def transcribe(self, audio: np.ndarray, **kwargs: Any) -> tuple[Any, Any]:
        self.calls.append({"audio": audio, **kwargs})
        return iter(self._segments), self._info


def make_stt(
    tmp_path: Path,
    model: FakeWhisperModel,
    factory_calls: list[dict[str, Any]],
) -> FasterWhisperSTT:
    def factory(model_name: str, **kwargs: Any) -> FakeWhisperModel:
        factory_calls.append({"model_name": model_name, **kwargs})
        return model

    return FasterWhisperSTT(
        model_name="tiny",
        device="cpu",
        compute_type="int8",
        language="zh",
        sample_rate=16_000,
        model_directory=tmp_path / "models",
        min_language_probability=0.3,
        min_average_log_probability=-1.2,
        model_factory=factory,
    )


def test_stt_lazily_loads_model_and_returns_validated_text(tmp_path: Path) -> None:
    model = FakeWhisperModel(
        [
            SimpleNamespace(text="现在", avg_logprob=-0.2),
            SimpleNamespace(text="几点", avg_logprob=-0.4),
        ]
    )
    factory_calls: list[dict[str, Any]] = []
    stt = make_stt(tmp_path, model, factory_calls)

    result = stt.transcribe(np.ones(16_000, dtype=np.float32))

    assert result.text == "现在几点"
    assert result.duration_seconds == 1.0
    assert result.language_probability == 0.95
    assert len(factory_calls) == 1
    assert factory_calls[0]["download_root"] == str((tmp_path / "models").resolve())
    assert model.calls[0]["vad_filter"] is True
    assert model.calls[0]["beam_size"] == 5
    assert model.calls[0]["vad_parameters"] == {
        "min_silence_duration_ms": 300
    }


def test_stt_passes_accuracy_hotwords_to_model(tmp_path: Path) -> None:
    model = FakeWhisperModel(
        [SimpleNamespace(text="打开记事本", avg_logprob=-0.1)]
    )
    stt = make_stt(tmp_path, model, [])
    stt._hotwords = "打开 记事本"

    stt.transcribe(np.ones(1000, dtype=np.float32))

    assert model.calls[0]["hotwords"] == "打开 记事本"


def test_cuda_device_prepares_project_cuda_libraries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = FakeWhisperModel([SimpleNamespace(text="测试", avg_logprob=-0.1)])
    stt = make_stt(tmp_path, model, [])
    stt._device = "cuda"
    calls: list[bool] = []
    monkeypatch.setattr(
        "jarvis.speech.stt.configure_cuda_dlls", lambda: calls.append(True)
    )

    stt.prepare()

    assert calls == [True]


def test_stt_normalizes_traditional_chinese_for_local_rules(tmp_path: Path) -> None:
    model = FakeWhisperModel(
        [SimpleNamespace(text="現在幾點", avg_logprob=-0.1)]
    )
    stt = make_stt(tmp_path, model, [])

    result = stt.transcribe(np.ones(1000, dtype=np.float32))

    assert result.text == "现在几点"


def test_stt_reuses_loaded_model(tmp_path: Path) -> None:
    model = FakeWhisperModel([SimpleNamespace(text="测试", avg_logprob=-0.1)])
    factory_calls: list[dict[str, Any]] = []
    stt = make_stt(tmp_path, model, factory_calls)

    stt.prepare()
    stt.transcribe(np.ones(1000, dtype=np.float32))
    stt.transcribe(np.ones(1000, dtype=np.float32))

    assert len(factory_calls) == 1


def test_uncertain_language_is_rejected(tmp_path: Path) -> None:
    model = FakeWhisperModel(
        [SimpleNamespace(text="测试", avg_logprob=-0.1)],
        language_probability=0.1,
    )

    with pytest.raises(TranscriptionError, match="语言"):
        make_stt(tmp_path, model, []).transcribe(
            np.ones(1000, dtype=np.float32)
        )


def test_low_confidence_or_empty_transcription_is_rejected(tmp_path: Path) -> None:
    low_model = FakeWhisperModel(
        [SimpleNamespace(text="不确定", avg_logprob=-2.0)]
    )
    empty_model = FakeWhisperModel([])

    with pytest.raises(TranscriptionError, match="置信度"):
        make_stt(tmp_path, low_model, []).transcribe(
            np.ones(1000, dtype=np.float32)
        )
    with pytest.raises(TranscriptionError, match="没有识别"):
        make_stt(tmp_path, empty_model, []).transcribe(
            np.ones(1000, dtype=np.float32)
        )
