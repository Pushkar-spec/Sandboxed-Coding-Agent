from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class RepositoryLimitError(ValueError):
    """Raised when repository discovery or reading exceeds configured resource limits."""

    def __init__(
        self,
        message: str,
        *,
        limit_name: str,
        limit_value: int | float,
        observed_value: int | float,
    ) -> None:
        super().__init__(message)
        self.limit_name = limit_name
        self.limit_value = limit_value
        self.observed_value = observed_value


class DiscoveryLimits(BaseModel):
    """Configurable resource limits for repository discovery and reading."""

    max_scanned_files: int = Field(default=5_000, gt=0)
    max_file_size_bytes: int = Field(default=1_000_000, gt=0)
    max_total_indexed_bytes: int = Field(default=50_000_000, gt=0)
    max_selected_files: int = Field(default=25, gt=0)
    max_total_content_bytes: int = Field(default=500_000, gt=0)
    max_discovery_time_s: float = Field(default=10.0, gt=0)
    limit_policy: Literal["error", "truncate"] = "error"


class FileMetadata(BaseModel):
    """Metadata describing a repository file."""

    path: Path
    extension: str
    size_bytes: int = Field(ge=0)


class RepositoryIndex(BaseModel):
    """Structured index of files discovered in a repository."""

    root: Path
    files: tuple[FileMetadata, ...] = ()
    truncated: bool = False
    warnings: tuple[str, ...] = ()


class FileContent(BaseModel):
    """Represent the contents of a repository file."""

    path: Path
    content: str
    size_bytes: int = Field(ge=0)


class FileReadFailure(BaseModel):
    """Represent a file that could not be read."""

    path: Path
    reason: str


class FileReadResult(BaseModel):
    """Store successful file reads and read failures."""

    files: tuple[FileContent, ...] = ()
    failures: tuple[FileReadFailure, ...] = ()
    truncated: bool = False
    warnings: tuple[str, ...] = ()


class RepositoryContext(BaseModel):
    """Task-specific repository information for downstream components."""

    root: Path
    task: str
    discovered_files: tuple[Path, ...] = ()
    relevant_files: tuple[Path, ...] = ()
    readable_files: tuple[Path, ...] = ()
    modifiable_files: tuple[Path, ...] = ()
    file_contents: tuple[FileContent, ...] = ()
    read_failures: tuple[FileReadFailure, ...] = ()
    truncated: bool = False
    warnings: tuple[str, ...] = ()
