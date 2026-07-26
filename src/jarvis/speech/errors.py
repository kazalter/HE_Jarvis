"""Expected voice subsystem failures."""


class SpeechError(RuntimeError):
    """Base class for recoverable voice failures."""


class AudioCaptureError(SpeechError):
    """Microphone recording could not complete safely."""


class TranscriptionError(SpeechError):
    """Speech recognition failed or was too uncertain."""


class TextToSpeechError(SpeechError):
    """Speech synthesis failed while text output remains available."""
