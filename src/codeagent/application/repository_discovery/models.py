from pathlib import Path

from pydantic import BaseModel, Field


class FileMetadata(BaseModel):
    """Metadata describing a repository file."""

    path: Path
    extension: str
    size_bytes: int = Field(ge=0)


class RepositoryIndex(BaseModel):
    """Structured index of files discovered in a repository."""

    root: Path
    files: tuple[FileMetadata, ...] = ()


class RepositoryContext(BaseModel):
    """Task-specific repository information for downstream components."""

    root: Path
    task: str
    relevant_files: tuple[Path, ...] = ()
