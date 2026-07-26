"""Provider-neutral LLM contract."""

from abc import ABC, abstractmethod

from jarvis.models import ChatMessage, LLMResponse


class BaseLLMProvider(ABC):
    name: str

    @abstractmethod
    def complete(
        self, messages: list[ChatMessage], *, json_mode: bool = False
    ) -> LLMResponse:
        """Return one completion without running tools or autonomous loops."""
