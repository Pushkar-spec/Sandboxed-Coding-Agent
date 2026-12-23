from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import httpx
import pytest
from ollama import RequestError, ResponseError

from codeagent.domain.model import LLMResponse, Message
from codeagent.llm.errors import (
    LLMConfigurationError,
    LLMRequestError,
    LLMTransientError,
)
from codeagent.llm.ollama_llm import OllamaLLM


def test_ollama_llm_successful_response() -> None:
    client = MagicMock()

    client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content="def add(a, b): return a + b"),
        prompt_eval_count=20,
        eval_count=12,
    )

    llm = OllamaLLM(client=client)

    response = llm.complete(
        system="You are a Python coding assistant.",
        messages=[
            Message(role="user", content="Write an add function."),
        ],
    )

    assert isinstance(response, LLMResponse)
    assert response.text == "def add(a, b): return a + b"
    assert response.input_tokens == 20
    assert response.output_tokens == 12

    client.chat.assert_called_once()


def test_ollama_llm_passes_system_and_user_messages() -> None:
    client = MagicMock()

    client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content="Hello"),
        prompt_eval_count=5,
        eval_count=2,
    )

    llm = OllamaLLM(client=client)

    llm.complete(
        system="You are helpful.",
        messages=[
            Message(role="user", content="Hello"),
        ],
    )

    call_args = client.chat.call_args.kwargs

    assert call_args["model"] == "qwen2.5:7b"
    assert call_args["messages"] == [
        {"role": "system", "content": "You are helpful."},
        {"role": "user", "content": "Hello"},
    ]


def test_ollama_llm_handles_empty_response() -> None:
    client = MagicMock()

    client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content=None),
        prompt_eval_count=None,
        eval_count=None,
    )

    llm = OllamaLLM(client=client)

    response = llm.complete(
        system="You are helpful.",
        messages=[
            Message(role="user", content="Say hello."),
        ],
    )

    assert response.text == ""
    assert response.input_tokens == 0
    assert response.output_tokens == 0


def test_connection_error_becomes_transient_error() -> None:
    client = Mock()
    client.chat.side_effect = httpx.ConnectError("Connection refused")

    llm = OllamaLLM(client=client)

    with pytest.raises(LLMTransientError):
        llm.complete("System", [Message(role="user", content="Hello")])

    
def test_timeout_becomes_transient_error() -> None:
    client = Mock()
    client.chat.side_effect = httpx.TimeoutException("Request timed out")

    llm = OllamaLLM(client=client)

    with pytest.raises(LLMTransientError):
        llm.complete("System", [Message(role="user", content="Hello")])


@pytest.mark.parametrize("status_code", [429, 500, 502, 503])
def test_temporary_server_errors_become_transient_errors(
    status_code: int,
) -> None:
    client = Mock()
    client.chat.side_effect = ResponseError(
        "Temporary server failure",
        status_code=status_code,
    )

    llm = OllamaLLM(client=client)

    with pytest.raises(LLMTransientError):
        llm.complete("System", [Message(role="user", content="Hello")])


@pytest.mark.parametrize("status_code", [401, 403])
def test_authentication_errors_do_not_trigger_fallback(
    status_code: int,
) -> None:
    client = Mock()
    client.chat.side_effect = ResponseError(
        "Authentication failed",
        status_code=status_code,
    )

    llm = OllamaLLM(client=client)

    with pytest.raises(LLMConfigurationError):
        llm.complete("System", [Message(role="user", content="Hello")])


def test_invalid_request_becomes_request_error() -> None:
    client = Mock()
    client.chat.side_effect = RequestError("Invalid request")

    llm = OllamaLLM(client=client)

    with pytest.raises(LLMRequestError):
        llm.complete("System", [Message(role="user", content="Hello")])


def test_unexpected_programming_error_is_not_translated() -> None:
    client = Mock()
    client.chat.side_effect = AttributeError("Unexpected bug")

    llm = OllamaLLM(client=client)

    with pytest.raises(AttributeError):
        llm.complete("System", [Message(role="user", content="Hello")])
