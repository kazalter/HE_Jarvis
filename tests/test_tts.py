import pytest

from jarvis.speech.errors import TextToSpeechError
from jarvis.speech.tts import WindowsSapiTTS


class FakeSpeaker:
    def __init__(self, fail: bool = False) -> None:
        self.Rate = 0
        self.Volume = 100
        self.fail = fail
        self.spoken: list[str] = []

    def Speak(self, text: str) -> None:
        if self.fail:
            raise RuntimeError("speaker unavailable")
        self.spoken.append(text)


def test_windows_sapi_tts_applies_settings_and_speaks() -> None:
    speaker = FakeSpeaker()
    tts = WindowsSapiTTS(rate=2, volume=80, speaker_factory=lambda: speaker)

    tts.speak("测试回答")

    assert speaker.Rate == 2
    assert speaker.Volume == 80
    assert speaker.spoken == ["测试回答"]


def test_windows_sapi_tts_failure_is_recoverable() -> None:
    tts = WindowsSapiTTS(speaker_factory=lambda: FakeSpeaker(fail=True))

    with pytest.raises(TextToSpeechError, match="播放失败"):
        tts.speak("测试")
