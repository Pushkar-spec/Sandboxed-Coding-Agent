from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from codeagent.application.repository_discovery.models import DiscoveryLimits


class Settings(BaseSettings):
    """Centralized application configuration."""

    model_config = SettingsConfigDict(
        env_prefix="CODEAGENT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["ollama", "gemini"] = "ollama"
    gemini_fallback_enabled: bool = False

    ollama_model: str = "qwen2.5:7b"
    testing_ollama_model: str = "qwen2.5-coder:3b"
    ollama_host: str = "http://localhost:11434"

    gemini_model: str = "gemini-3.8-flash"
    gemini_api_key: str | None = Field(
        default=None,
        repr=False,
    )

    discovery_max_scanned_files: int = Field(default=5_000, gt=0)
    discovery_max_file_size_bytes: int = Field(default=1_000_000, gt=0)
    discovery_max_total_indexed_bytes: int = Field(default=50_000_000, gt=0)
    discovery_max_selected_files: int = Field(default=25, gt=0)
    discovery_max_total_content_bytes: int = Field(default=500_000, gt=0)
    discovery_max_time_s: float = Field(default=10.0, gt=0)
    discovery_limit_policy: Literal["error", "truncate"] = "error"

    def discovery_limits(self) -> DiscoveryLimits:
        """Build validated repository discovery limits from settings."""

        return DiscoveryLimits(
            max_scanned_files=self.discovery_max_scanned_files,
            max_file_size_bytes=self.discovery_max_file_size_bytes,
            max_total_indexed_bytes=self.discovery_max_total_indexed_bytes,
            max_selected_files=self.discovery_max_selected_files,
            max_total_content_bytes=self.discovery_max_total_content_bytes,
            max_discovery_time_s=self.discovery_max_time_s,
            limit_policy=self.discovery_limit_policy,
        )
