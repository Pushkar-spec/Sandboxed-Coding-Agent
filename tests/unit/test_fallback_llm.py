
from unittest.mock import Mock

import pytest

from codeagent.domain.model import LLMResponse, Message
from codeagent.llm.errors import (
    LLMConfigurationError,
    LLMRequestError,
    LLMTransientError,
)
from codeagent.llm.fallback_llm import FallbackLLM


@pytest.fixture
def messages() -> list[Message]:
    return [Message(role="user", content="Write a Python function.")]


@pytest.fixture
def successful_response() -> LLMResponse:
    return LLMResponse(
        text="def hello(): return 'Hello'",
        input_tokens=10,
        output_tokens=8,
    )


def test_primary_success_does_not_call_fallback(
    messages: list[Message],
    successful_response: LLMResponse,
) -> None:
    primary = Mock()
    fallback = Mock()

    primary.complete.return_value = successful_response

    llm = FallbackLLM(primary=primary, fallback=fallback)

    result = llm.complete("You are a coding agent.", messages)

    assert result == successful_response
    primary.complete.assert_called_once_with(
        "You are a coding agent.", messages
    )
    fallback.complete.assert_not_called()


def test_transient_primary_failure_calls_fallback(
    messages: list[Message],
    successful_response: LLMResponse,
) -> None:
    primary = Mock()
    fallback = Mock()

    primary.complete.side_effect = LLMTransientError("Ollama unavailable")
    fallback.complete.return_value = successful_response

    llm = FallbackLLM(primary=primary, fallback=fallback)

    result = llm.complete("You are a coding agent.", messages)

    assert result == successful_response
    primary.complete.assert_called_once()
    fallback.complete.assert_called_once_with(
        "You are a coding agent.", messages
    )


@pytest.mark.parametrize(
    "error",
    [
        LLMConfigurationError("Invalid configuration"),
        LLMRequestError("Invalid request"),
        AttributeError("Unexpected programming error"),
    ],
)
def test_non_transient_primary_failure_does_not_call_fallback(
    messages: list[Message],
    error: Exception,
) -> None:
    primary = Mock()
    fallback = Mock()

    primary.complete.side_effect = error

    llm = FallbackLLM(primary=primary, fallback=fallback)

    with pytest.raises(type(error)):
        llm.complete("You are a coding agent.", messages)

    fallback.complete.assert_not_called()


def test_both_providers_failing_raises_runtime_error(
    messages: list[Message],
) -> None:
    primary = Mock()
    fallback = Mock()

    primary.complete.side_effect = LLMTransientError("Ollama unavailable")
    fallback.complete.side_effect = LLMTransientError("Gemini unavailable")

    llm = FallbackLLM(primary=primary, fallback=fallback)

    with pytest.raises(RuntimeError, match="Primary and fallback"):
        llm.complete("You are a coding agent.", messages)

    primary.complete.assert_called_once()
    fallback.complete.assert_called_once()
