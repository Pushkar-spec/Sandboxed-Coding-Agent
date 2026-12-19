from pathlib import Path

from codeagent.application.repository_discovery.models import (
    FileMetadata,
    RepositoryIndex,
)


class RepositoryIndexBuilder:
    """Build a structured repository index from discovered paths."""

    def build(
        self,
        root: Path,
        paths: list[Path],
    ) -> RepositoryIndex:
        """Create file metadata and return a repository index."""

        root = root.resolve()
        file_metadata: list[FileMetadata] = []

        for relative_path in paths:
            absolute_path = root / relative_path

            if not absolute_path.is_file():
                continue

            metadata = FileMetadata(
                path=relative_path,
                extension=absolute_path.suffix.lower(),
                size_bytes=absolute_path.stat().st_size,
            )

            file_metadata.append(metadata)

        return RepositoryIndex(
            root=root,
            files=tuple(file_metadata),
        )
