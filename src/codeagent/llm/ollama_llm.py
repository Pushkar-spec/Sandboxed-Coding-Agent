
import httpx
from ollama import Client, RequestError, ResponseError

from codeagent.domain.model import LLMResponse, Message
from codeagent.llm.errors import (
    LLMConfigurationError,
    LLMRequestError,
    LLMTransientError,
)


class OllamaLLM:
    """Ollama implementation of the LLM port."""

    def __init__(
        self,
        model: str = "qwen2.5:7b",
        host: str = "http://localhost:11434",
        client: Client | None = None,
    ) -> None:
        self.model = model
        self.client = client or Client(host=host)

    def complete(
        self,
        system: str,
        messages: list[Message],
    ) -> LLMResponse:
        """Generate a response using Ollama."""

        ollama_messages = [
            {"role": "system", "content": system},
            *[
                {"role": message.role, "content": message.content}
                for message in messages
            ],
        ]

        try:
            response = self.client.chat(
                model=self.model,
                messages=ollama_messages,
            )

        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMTransientError(
                "Ollama is unavailable or the request timed out."
            ) from exc

        except ResponseError as exc:
            if exc.status_code == 429 or exc.status_code >= 500:
                raise LLMTransientError(
                    f"Ollama temporary server error: {exc}"
                ) from exc

            if exc.status_code in (401, 403):
                raise LLMConfigurationError(
                    f"Ollama authentication error: {exc}"
                ) from exc

            raise LLMRequestError(
                f"Ollama rejected the request: {exc}"
            ) from exc

        except RequestError as exc:
            raise LLMRequestError(
                f"Invalid Ollama request: {exc}"
            ) from exc

        return LLMResponse(
            text=response.message.content or "",
            input_tokens=response.prompt_eval_count or 0,
            output_tokens=response.eval_count or 0,
        )
