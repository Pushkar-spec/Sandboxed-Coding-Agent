
from types import SimpleNamespace
from unittest.mock import MagicMock

from codeagent.domain.model import LLMResponse, Message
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
