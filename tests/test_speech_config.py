import pytest
from pydantic import ValidationError

from jarvis.config import SpeechSettings, TTSSettings


def test_speech_defaults_are_disabled_and_bounded() -> None:
    settings = SpeechSettings()

    assert settings.enabled is False
    assert settings.whisper_model == "small"
    assert settings.device == "cpu"
    assert settings.max_recording_seconds == 60.0


def test_speech_rejects_invalid_duration_range() -> None:
    with pytest.raises(ValidationError, match="min_recording_seconds"):
        SpeechSettings(min_recording_seconds=2, max_recording_seconds=1)


def test_tts_settings_validate_windows_sapi_limits() -> None:
    with pytest.raises(ValidationError):
        TTSSettings(volume=101)
