from ollama import Client

from codeagent.domain.model import LLMResponse, Message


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
        """Generate a response using a locally hosted Ollama model."""

        ollama_messages = [
            {"role": "system", "content": system},
            *[{"role": message.role, "content": message.content} for message in messages],
        ]

        response = self.client.chat(
            model=self.model,
            messages=ollama_messages,
        )

        return LLMResponse(
            text=response.message.content or "",
            input_tokens=response.prompt_eval_count or 0,
            output_tokens=response.eval_count or 0,
        )
