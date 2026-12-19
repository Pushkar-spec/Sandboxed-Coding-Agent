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


class RepositoryContext(BaseModel):
    """Task-specific repository information for downstream components."""

    root: Path
    task: str
    relevant_files: tuple[Path, ...] = ()
    file_contents: tuple[FileContent, ...] = ()
    read_failures: tuple[FileReadFailure, ...] = ()
