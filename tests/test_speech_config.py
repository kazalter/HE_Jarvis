import pytest
from pydantic import ValidationError

from jarvis.config import SpeechSettings, TTSSettings


def test_speech_defaults_are_disabled_and_bounded() -> None:
    settings = SpeechSettings()

    assert settings.enabled is False
    assert settings.whisper_model == "small"
    assert settings.device == "cpu"
    assert settings.max_recording_seconds == 60.0
    assert settings.beam_size == 5
    assert "记事本" in settings.hotwords
    assert settings.vad_min_silence_ms == 300


def test_speech_rejects_invalid_accuracy_settings() -> None:
    with pytest.raises(ValidationError):
        SpeechSettings(beam_size=0)
    with pytest.raises(ValidationError):
        SpeechSettings(vad_min_silence_ms=50)


def test_speech_rejects_invalid_duration_range() -> None:
    with pytest.raises(ValidationError, match="min_recording_seconds"):
        SpeechSettings(min_recording_seconds=2, max_recording_seconds=1)


def test_tts_settings_validate_windows_sapi_limits() -> None:
    with pytest.raises(ValidationError):
        TTSSettings(volume=101)
