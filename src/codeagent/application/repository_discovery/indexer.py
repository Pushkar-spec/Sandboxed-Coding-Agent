from pathlib import Path
from typing import Literal

from codeagent.application.repository_discovery.models import (
    FileMetadata,
    RepositoryIndex,
    RepositoryLimitError,
)


class RepositoryIndexBuilder:
    """Build a structured repository index from discovered paths."""

    def __init__(
        self,
        max_file_size_bytes: int = 1_000_000,
        max_total_indexed_bytes: int = 50_000_000,
        limit_policy: Literal["error", "truncate"] = "error",
    ) -> None:
        self.max_file_size_bytes = max_file_size_bytes
        self.max_total_indexed_bytes = max_total_indexed_bytes
        self.limit_policy = limit_policy

    def build(
        self,
        root: Path,
        paths: list[Path],
    ) -> RepositoryIndex:
        """Create file metadata and return a repository index within size limits."""

        root = root.resolve()
        file_metadata: list[FileMetadata] = []
        warnings: list[str] = []
        truncated = False
        total_bytes = 0

        for relative_path in sorted(paths):
            if relative_path.is_absolute():
                continue

            candidate = root / relative_path
            if candidate.is_symlink():
                continue

            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue

            if not resolved.is_relative_to(root) or not resolved.is_file():
                continue

            size_bytes = resolved.stat().st_size

            if size_bytes > self.max_file_size_bytes:
                message = (
                    f"File '{relative_path.as_posix()}' ({size_bytes} bytes) exceeds "
                    f"maximum indexed file size ({self.max_file_size_bytes} bytes)."
                )
                if self.limit_policy == "error":
                    raise RepositoryLimitError(
                        message,
                        limit_name="max_file_size_bytes",
                        limit_value=self.max_file_size_bytes,
                        observed_value=size_bytes,
                    )
                truncated = True
                warnings.append(message)
                continue

            if total_bytes + size_bytes > self.max_total_indexed_bytes:
                message = (
                    "Aggregate indexed size exceeds maximum "
                    f"({self.max_total_indexed_bytes} bytes)."
                )
                if self.limit_policy == "error":
                    raise RepositoryLimitError(
                        message,
                        limit_name="max_total_indexed_bytes",
                        limit_value=self.max_total_indexed_bytes,
                        observed_value=total_bytes + size_bytes,
                    )
                truncated = True
                warnings.append(message)
                break

            total_bytes += size_bytes
            metadata = FileMetadata(
                path=relative_path,
                extension=resolved.suffix.lower(),
                size_bytes=size_bytes,
            )
            file_metadata.append(metadata)

        return RepositoryIndex(
            root=root,
            files=tuple(file_metadata),
            truncated=truncated,
            warnings=tuple(warnings),
        )
