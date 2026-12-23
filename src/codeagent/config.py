
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application configuration."""

    model_config = SettingsConfigDict(
        env_prefix="CODEAGENT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["ollama", "gemini"] = "ollama"

    ollama_model: str = "qwen2.5:7b"
    ollama_host: str = "http://localhost:11434"

    gemini_model: str = "gemini-3.8-flash"
    gemini_api_key: str | None = Field(
        default=None,
        repr=False,
    )
