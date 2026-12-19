from pathlib import Path

from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)
from codeagent.application.repository_discovery.indexer import (
    RepositoryIndexBuilder,
)
from codeagent.application.repository_discovery.models import (
    FileReadFailure,
    RepositoryContext,
)
from codeagent.application.repository_discovery.retriever import (
    RepositoryRetriever,
)
from codeagent.application.repository_discovery.scanner import (
    RepositoryScanner,
)
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)


class RepositoryDiscovery:
    """Coordinate repository scanning, retrieval, and file reading."""

    def __init__(
        self,
        scanner: RepositoryScanner | None = None,
        index_builder: RepositoryIndexBuilder | None = None,
        retriever: RepositoryRetriever | None = None,
        content_reader: FileContentReader | None = None,
        sensitive_file_filter: SensitiveFileFilter | None = None,
    ) -> None:
        self.scanner = scanner if scanner is not None else RepositoryScanner()
        self.index_builder = (
            index_builder if index_builder is not None else RepositoryIndexBuilder()
        )
        self.retriever = retriever if retriever is not None else RepositoryRetriever()
        self.content_reader = content_reader if content_reader is not None else FileContentReader()
        self.sensitive_file_filter = (
            sensitive_file_filter if sensitive_file_filter is not None else SensitiveFileFilter()
        )

    def discover(self, root: Path, task: str) -> RepositoryContext:
        """Discover relevant files and safely read their contents."""

        root = root.resolve()

        paths = self.scanner.scan(root)
        index = self.index_builder.build(root, paths)
        relevant_files = self.retriever.retrieve(task, index)

        safe_files: list[Path] = []
        failures: list[FileReadFailure] = []

        for path in relevant_files:
            relative_path = Path(path)

            if self.sensitive_file_filter.is_sensitive(relative_path):
                failures.append(
                    FileReadFailure(
                        path=relative_path,
                        reason="File excluded because it is sensitive",
                    )
                )
            else:
                safe_files.append(relative_path)

        read_result = self.content_reader.read(
            root,
            tuple(safe_files),
        )

        return RepositoryContext(
            root=root,
            task=task,
            relevant_files=tuple(Path(path) for path in relevant_files),
            file_contents=read_result.files,
            read_failures=tuple(failures) + read_result.failures,
        )
