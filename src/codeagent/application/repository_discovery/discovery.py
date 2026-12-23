import time
from pathlib import Path

from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)
from codeagent.application.repository_discovery.indexer import (
    RepositoryIndexBuilder,
)
from codeagent.application.repository_discovery.models import (
    DiscoveryLimits,
    FileReadFailure,
    RepositoryContext,
    RepositoryLimitError,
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
        limits: DiscoveryLimits | None = None,
    ) -> None:
        self.limits = limits if limits is not None else DiscoveryLimits()
        self.sensitive_file_filter = (
            sensitive_file_filter if sensitive_file_filter is not None else SensitiveFileFilter()
        )
        self.scanner = (
            scanner
            if scanner is not None
            else RepositoryScanner(
                max_scanned_files=self.limits.max_scanned_files,
                max_scan_time_s=self.limits.max_discovery_time_s,
                limit_policy=self.limits.limit_policy,
            )
        )
        self.index_builder = (
            index_builder
            if index_builder is not None
            else RepositoryIndexBuilder(
                max_file_size_bytes=self.limits.max_file_size_bytes,
                max_total_indexed_bytes=self.limits.max_total_indexed_bytes,
                limit_policy=self.limits.limit_policy,
            )
        )
        self.retriever = (
            retriever
            if retriever is not None
            else RepositoryRetriever(
                max_results=self.limits.max_selected_files,
                sensitive_file_filter=self.sensitive_file_filter,
            )
        )
        self.content_reader = (
            content_reader
            if content_reader is not None
            else FileContentReader(
                max_file_size_bytes=self.limits.max_file_size_bytes,
                max_files_to_read=self.limits.max_selected_files,
                max_total_content_bytes=self.limits.max_total_content_bytes,
                limit_policy=self.limits.limit_policy,
            )
        )

    def discover(self, root: Path, task: str) -> RepositoryContext:
        """Discover relevant files and safely read their contents within resource limits."""

        start_time = time.monotonic()
        root = root.resolve()

        paths = self.scanner.scan(root)
        index = self.index_builder.build(root, paths)
        discovered_files = tuple(file.path for file in index.files)

        warnings: list[str] = list(getattr(self.scanner, "last_warnings", ()))
        warnings.extend(index.warnings)
        truncated = bool(getattr(self.scanner, "last_truncated", False)) or index.truncated

        elapsed = time.monotonic() - start_time
        if elapsed > self.limits.max_discovery_time_s:
            message = (
                f"Repository discovery exceeded time limit ({self.limits.max_discovery_time_s}s)."
            )
            if self.limits.limit_policy == "error":
                raise RepositoryLimitError(
                    message,
                    limit_name="max_discovery_time_s",
                    limit_value=self.limits.max_discovery_time_s,
                    observed_value=elapsed,
                )
            truncated = True
            warnings.append(message)

        retrieved_files = self.retriever.retrieve(task, index)

        readable_files: list[Path] = []
        failures: list[FileReadFailure] = []

        for path in retrieved_files:
            relative_path = Path(path)

            try:
                normalized = normalize_safe_relative_path(relative_path)
            except ValueError as exc:
                failures.append(
                    FileReadFailure(
                        path=relative_path,
                        reason=str(exc),
                    )
                )
                continue

            safe_relative = Path(normalized)
            if self.sensitive_file_filter.is_sensitive(safe_relative):
                failures.append(
                    FileReadFailure(
                        path=safe_relative,
                        reason="File excluded because it is sensitive",
                    )
                )
            else:
                readable_files.append(safe_relative)

        read_result = self.content_reader.read(
            root,
            tuple(readable_files),
        )

        truncated = truncated or read_result.truncated
        warnings.extend(read_result.warnings)

        modifiable_files = tuple(
            file.path
            for file in read_result.files
            if not self.sensitive_file_filter.is_sensitive(file.path)
        )

        return RepositoryContext(
            root=root,
            task=task,
            discovered_files=discovered_files,
            relevant_files=tuple(readable_files),
            readable_files=tuple(readable_files),
            modifiable_files=modifiable_files,
            file_contents=read_result.files,
            read_failures=tuple(failures) + read_result.failures,
            truncated=truncated,
            warnings=tuple(warnings),
        )
