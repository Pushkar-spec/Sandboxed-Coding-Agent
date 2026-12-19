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
        """Read selected files and return successful reads and failures."""

        root = root.resolve()

        files: list[FileContent] = []
        failures: list[FileReadFailure] = []

        for relative_path in paths:
            absolute_path = root / relative_path

            try:
                content_bytes = absolute_path.read_bytes()
                content = content_bytes.decode("utf-8")

                files.append(
                    FileContent(
                        path=relative_path,
                        content=content,
                        size_bytes=len(content_bytes),
                    )
                )

            except (OSError, UnicodeDecodeError) as error:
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
