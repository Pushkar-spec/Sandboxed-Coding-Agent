
import logging

from codeagent.domain.model import LLMResponse, Message
from codeagent.domain.ports import LLM
from codeagent.llm.errors import LLMTransientError

logger = logging.getLogger(__name__)


class FallbackLLM:
    """Uses Ollama first and Gemini when Ollama has a transient failure."""

    def __init__(
        self,
        primary: LLM,
        fallback: LLM,
    ) -> None:
        self.primary = primary
        self.fallback = fallback

    def complete(
        self,
        system: str,
        messages: list[Message],
    ) -> LLMResponse:
        """Try primary first, then fallback on transient failure."""

        try:
            return self.primary.complete(system, messages)

        except LLMTransientError as primary_error:
            logger.warning(
                "Primary LLM failed temporarily. Switching to fallback: %s",
                primary_error,
            )

            try:
                return self.fallback.complete(system, messages)

            except Exception as fallback_error:
                raise RuntimeError(
                    "Primary and fallback LLM providers failed. "
                    f"Primary error: {primary_error}"
                ) from fallback_error
