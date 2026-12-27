from codeagent.config import Settings
from codeagent.domain.ports import LLM
from codeagent.llm.errors import LLMConfigurationError
from codeagent.llm.fallback_llm import FallbackLLM
from codeagent.llm.gemini_llm import GeminiLLM
from codeagent.llm.ollama_llm import OllamaLLM


def create_llm(settings: Settings) -> LLM:
    """Create the configured LLM provider and optional fallback."""

    if settings.llm_provider == "gemini":
        if not settings.gemini_api_key:
            raise LLMConfigurationError("Gemini API key is required when Gemini is selected.")

        return GeminiLLM(
            model=settings.gemini_model,
            api_key=settings.gemini_api_key,
        )

    ollama = OllamaLLM(
        model=settings.ollama_model,
        host=settings.ollama_host,
    )

    if not settings.gemini_fallback_enabled:
        return ollama

    if not settings.gemini_api_key:
        raise LLMConfigurationError("Gemini API key is required when Gemini fallback is enabled.")

    gemini = GeminiLLM(
        model=settings.gemini_model,
        api_key=settings.gemini_api_key,
    )

    return FallbackLLM(
        primary=ollama,
        fallback=gemini,
    )

def create_testing_llm(settings: Settings) -> LLM:
    """Create the dedicated LLM for test generation."""

    return OllamaLLM(
        model=settings.testing_ollama_model,
        host=settings.ollama_host,
    )