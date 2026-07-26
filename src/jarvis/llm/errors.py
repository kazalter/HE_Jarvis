"""Explicit LLM configuration and transport failures."""


class LLMError(RuntimeError):
    """Base class for expected LLM failures."""


class LLMConfigurationError(LLMError):
    """Raised when an enabled provider lacks required configuration."""


class LLMProviderError(LLMError):
    """Raised when a provider request or response fails."""
