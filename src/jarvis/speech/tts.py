"""Optional Windows SAPI text-to-speech output."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jarvis.speech.errors import TextToSpeechError

SpeakerFactory = Callable[[], Any]


class WindowsSapiTTS:
    """Speak text with the built-in Windows SAPI voice."""

    def __init__(
        self,
        rate: int = 0,
        volume: int = 100,
        speaker_factory: SpeakerFactory | None = None,
    ) -> None:
        self._rate = rate
        self._volume = volume
        self._speaker_factory = speaker_factory
        self._speaker: Any | None = None

    def _load_speaker(self) -> Any:
        if self._speaker is not None:
            return self._speaker
        try:
            if self._speaker_factory is not None:
                speaker = self._speaker_factory()
            else:
                import pythoncom
                import win32com.client

                pythoncom.CoInitialize()
                speaker = win32com.client.Dispatch("SAPI.SpVoice")
            speaker.Rate = self._rate
            speaker.Volume = self._volume
        except Exception as exc:
            raise TextToSpeechError("Windows SAPI 初始化失败。") from exc
        self._speaker = speaker
        return speaker

    def speak(self, text: str) -> None:
        normalized = text.strip()
        if not normalized:
            return
        try:
            self._load_speaker().Speak(normalized)
        except TextToSpeechError:
            raise
        except Exception as exc:
            raise TextToSpeechError("Windows SAPI 播放失败。") from exc
