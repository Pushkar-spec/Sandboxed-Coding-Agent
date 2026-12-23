from pathlib import Path
from typing import Literal

from codeagent.application.repository_discovery.models import (
    FileContent,
    FileReadFailure,
    FileReadResult,
    RepositoryLimitError,
)


class FileContentReader:
    """Read repository files and collect read failures within bounded resource limits."""

    MAX_FILE_SIZE_BYTES = 1_000_000

    def __init__(
        self,
        max_file_size_bytes: int = MAX_FILE_SIZE_BYTES,
        max_files_to_read: int = 25,
        max_total_content_bytes: int = 500_000,
        limit_policy: Literal["error", "truncate"] = "error",
    ) -> None:
        self.max_file_size_bytes = max_file_size_bytes
        self.max_files_to_read = max_files_to_read
        self.max_total_content_bytes = max_total_content_bytes
        self.limit_policy = limit_policy

    def read(
        self,
        root: Path,
        paths: tuple[Path, ...],
    ) -> FileReadResult:
        """Read selected files while preventing repository path escape and unbounded memory use."""

        root = root.resolve(strict=True)

        files: list[FileContent] = []
        failures: list[FileReadFailure] = []
        warnings: list[str] = []
        truncated = False
        total_bytes = 0

        if len(paths) > self.max_files_to_read:
            message = (
                f"Selected file count ({len(paths)}) exceeds maximum read limit "
                f"({self.max_files_to_read})."
            )
            if self.limit_policy == "error":
                raise RepositoryLimitError(
                    message,
                    limit_name="max_selected_files",
                    limit_value=self.max_files_to_read,
                    observed_value=len(paths),
                )
            truncated = True
            warnings.append(message)
            for skipped_path in paths[self.max_files_to_read :]:
                failures.append(
                    FileReadFailure(
                        path=skipped_path,
                        reason="File skipped because maximum read file count was reached",
                    )
                )
            paths = paths[: self.max_files_to_read]

        for idx, relative_path in enumerate(paths):
            try:
                if relative_path.is_absolute():
                    raise ValueError("Absolute paths are not allowed")

                absolute_path = (root / relative_path).resolve(strict=True)

                if not absolute_path.is_relative_to(root):
                    raise ValueError("Path escapes the repository root")

                if not absolute_path.is_file():
                    raise ValueError("Path is not a regular file")

                file_size = absolute_path.stat().st_size

                if file_size > self.max_file_size_bytes:
                    raise ValueError("File exceeds maximum allowed size")

                if total_bytes + file_size > self.max_total_content_bytes:
                    message = (
                        f"Aggregate read content size exceeds limit "
                        f"({self.max_total_content_bytes} bytes)."
                    )
                    if self.limit_policy == "error":
                        raise RepositoryLimitError(
                            message,
                            limit_name="max_total_content_bytes",
                            limit_value=self.max_total_content_bytes,
                            observed_value=total_bytes + file_size,
                        )
                    truncated = True
                    warnings.append(message)
                    for skipped_path in paths[idx:]:
                        failures.append(
                            FileReadFailure(
                                path=skipped_path,
                                reason="File skipped because aggregate content limit was reached",
                            )
                        )
                    break

                content_bytes = absolute_path.read_bytes()

                if b"\x00" in content_bytes:
                    raise ValueError("Binary files are not supported")

                content = content_bytes.decode("utf-8")
                total_bytes += len(content_bytes)

                files.append(
                    FileContent(
                        path=relative_path,
                        content=content,
                        size_bytes=len(content_bytes),
                    )
                )

            except (OSError, UnicodeDecodeError, ValueError) as error:
                if isinstance(error, RepositoryLimitError):
                    raise
                failures.append(
                    FileReadFailure(
                        path=relative_path,
                        reason=str(error),
                    )
                )

        return FileReadResult(
            files=tuple(files),
            failures=tuple(failures),
            truncated=truncated,
            warnings=tuple(warnings),
        )
