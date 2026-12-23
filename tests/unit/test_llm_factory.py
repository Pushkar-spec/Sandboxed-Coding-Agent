
from unittest.mock import Mock

import pytest

from codeagent.config import Settings
from codeagent.llm import llm_factory
from codeagent.llm.errors import LLMConfigurationError
from codeagent.llm.fallback_llm import FallbackLLM


def test_factory_creates_primary_and_fallback_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None,
        ollama_model="qwen2.5:7b",
        ollama_host="http://localhost:11434",
        gemini_model="gemini-3.8-flash",
        gemini_api_key="test-api-key",
    )

    mock_ollama = Mock()
    mock_gemini = Mock()

    ollama_constructor = Mock(return_value=mock_ollama)
    gemini_constructor = Mock(return_value=mock_gemini)

    monkeypatch.setattr(
        llm_factory,
        "OllamaLLM",
        ollama_constructor,
    )
    monkeypatch.setattr(
        llm_factory,
        "GeminiLLM",
        gemini_constructor,
    )

    result = llm_factory.create_llm(settings)

    ollama_constructor.assert_called_once_with(
        model="qwen2.5:7b",
        host="http://localhost:11434",
    )

    gemini_constructor.assert_called_once_with(
        model="gemini-3.8-flash",
        api_key="test-api-key",
    )

    assert isinstance(result, FallbackLLM)
    assert result.primary is mock_ollama
    assert result.fallback is mock_gemini


def test_factory_rejects_missing_gemini_api_key() -> None:
    settings = Settings(_env_file=None)

    with pytest.raises(
        LLMConfigurationError,
        match="Gemini API key is required",
    ):
        llm_factory.create_llm(settings)
