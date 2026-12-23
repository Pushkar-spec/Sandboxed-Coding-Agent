
import httpx
from google import genai
from google.genai import Client, errors, types

from codeagent.domain.model import LLMResponse, Message
from codeagent.llm.errors import (
    LLMConfigurationError,
    LLMRequestError,
    LLMTransientError,
)


class GeminiLLM:
    """Gemini implementation of the LLM port."""

    def __init__(
        self,
        model: str = "gemini-3.8-flash",
        api_key: str | None = None,
        client: Client | None = None,
    ) -> None:
        self.model = model

        if client is None and not api_key:
            raise LLMConfigurationError(
                "Gemini API key is required."
            )

        self.client = client or genai.Client(api_key=api_key)

    def complete(
        self,
        system: str,
        messages: list[Message],
    ) -> LLMResponse:
        """Generate a response using Gemini."""

        contents = [
            types.Content(
                role="model" if message.role == "assistant" else message.role,
                parts=[types.Part.from_text(text=message.content)],
            )
            for message in messages
        ]

        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                ),
            )

        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMTransientError(
                "Gemini connection failed or timed out."
            ) from exc

        except errors.APIError as exc:
            if exc.code == 429 or exc.code >= 500:
                raise LLMTransientError(
                    f"Gemini temporary API failure: {exc}"
                ) from exc

            if exc.code in (401, 403):
                raise LLMConfigurationError(
                    f"Gemini authentication failure: {exc}"
                ) from exc

            raise LLMRequestError(
                f"Gemini rejected the request: {exc}"
            ) from exc

        usage = response.usage_metadata

        return LLMResponse(
            text=response.text or "",
            input_tokens=(
                usage.prompt_token_count or 0 if usage else 0
            ),
            output_tokens=(
                usage.candidates_token_count or 0 if usage else 0
            ),
        )
