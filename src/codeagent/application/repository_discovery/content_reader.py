from pathlib import Path

from codeagent.application.repository_discovery.models import (
    FileContent,
    FileReadFailure,
    FileReadResult,
)


class FileContentReader:
    """Read repository files and collect read failures."""

    def read(
        self,
        root: Path,
        paths: tuple[Path, ...],
    ) -> FileReadResult:
        """Read selected files while preventing repository path escape."""

        root = root.resolve(strict=True)

        files: list[FileContent] = []
        failures: list[FileReadFailure] = []

        for relative_path in paths:
            try:
                if relative_path.is_absolute():
                    raise ValueError("Absolute paths are not allowed")

                absolute_path = (root / relative_path).resolve(strict=True)

                if not absolute_path.is_relative_to(root):
                    raise ValueError("Path escapes the repository root")

                if not absolute_path.is_file():
                    raise ValueError("Path is not a regular file")

                content_bytes = absolute_path.read_bytes()
                content = content_bytes.decode("utf-8")

                files.append(
                    FileContent(
                        path=relative_path,
                        content=content,
                        size_bytes=len(content_bytes),
                    )
                )

            except (OSError, UnicodeDecodeError, ValueError) as error:
                failures.append(
                    FileReadFailure(
                        path=relative_path,
                        reason=str(error),
                    )
                )

        return FileReadResult(
            files=tuple(files),
            failures=tuple(failures),
        )
