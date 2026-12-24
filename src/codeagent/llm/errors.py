class LLMProviderError(Exception):
    """Base exception for LLM provider failures."""


class LLMTransientError(LLMProviderError):
    """A temporary provider failure that may be retried."""


class LLMConfigurationError(LLMProviderError):
    """A provider configuration or authentication failure."""


class LLMRequestError(LLMProviderError):
    """The provider rejected an invalid request."""
