from pathlib import Path

from codeagent.application.repository_discovery.indexer import (
    RepositoryIndexBuilder,
)
from codeagent.application.repository_discovery.models import (
    RepositoryContext,
)
from codeagent.application.repository_discovery.retriever import (
    RepositoryRetriever,
)
from codeagent.application.repository_discovery.scanner import (
    RepositoryScanner,
)


class RepositoryDiscovery:
    """Coordinate repository scanning, indexing, and retrieval."""

    def __init__(
        self,
        scanner: RepositoryScanner | None = None,
        retriever: RepositoryRetriever | None = None,
    ) -> None:
        self.scanner = scanner or RepositoryScanner()
        self.retriever = retriever or RepositoryRetriever()
        self.index_builder = RepositoryIndexBuilder()

    def discover(self, root: Path, task: str) -> RepositoryContext:
        """Build task-specific context from a repository."""

        paths = self.scanner.scan(root)
        index = self.index_builder.build(root, paths)
        relevant_files = self.retriever.retrieve(task, index)

        return RepositoryContext(
            root=root,
            task=task,
            relevant_files=tuple(Path(path) for path in relevant_files),
        )
