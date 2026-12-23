import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.domain.model import SandboxResult


class WorkspaceSecurityError(ValueError):
    """Raised when workspace staging or artifact collection violates security rules."""


@dataclass(frozen=True)
class ExecutionWorkspace:
    """Isolated temporary directory prepared for one sandbox execution."""

    path: Path
    seeded_files: frozenset[str] = frozenset()


class ExecutionWorkspaceManager:
    """Create, populate, validate, and clean up isolated execution workspaces."""

    def __init__(
        self,
        sensitive_file_filter: SensitiveFileFilter | None = None,
    ) -> None:
        self.sensitive_file_filter = (
            sensitive_file_filter if sensitive_file_filter is not None else SensitiveFileFilter()
        )

    @contextmanager
    def isolated_workspace(
        self,
        source_root: Path | None = None,
        approved_files: tuple[Path | str, ...] = (),
        sensitive_file_filter: SensitiveFileFilter | None = None,
    ) -> Iterator[ExecutionWorkspace]:
        """Provision a clean temporary workspace containing only approved files."""

        active_filter = sensitive_file_filter or self.sensitive_file_filter

        with tempfile.TemporaryDirectory(prefix="codeagent-workspace-") as temp_dir:
            workspace_root = Path(temp_dir).resolve(strict=True)
            seeded: set[str] = set()

            if source_root is not None and approved_files:
                resolved_root = source_root.resolve(strict=True)
                for raw_path in approved_files:
                    normalized = self._copy_approved_file(
                        source_root=resolved_root,
                        workspace_root=workspace_root,
                        raw_path=raw_path,
                        sensitive_file_filter=active_filter,
                    )
                    seeded.add(normalized)

            yield ExecutionWorkspace(
                path=workspace_root,
                seeded_files=frozenset(seeded),
            )

    def _copy_approved_file(
        self,
        source_root: Path,
        workspace_root: Path,
        raw_path: Path | str,
        sensitive_file_filter: SensitiveFileFilter,
    ) -> str:
        """Validate and copy a single approved file without following symlinks."""

        try:
            normalized = normalize_safe_relative_path(raw_path)
        except ValueError as exc:
            raise WorkspaceSecurityError(str(exc)) from exc

        relative_path = Path(normalized)
        if sensitive_file_filter.is_sensitive(relative_path):
            raise WorkspaceSecurityError(
                f"Refusing to copy sensitive file into workspace: '{normalized}'"
            )

        self._assert_no_symlinks_along_path(source_root, relative_path.parts)

        candidate = source_root / relative_path
        try:
            resolved_source = candidate.resolve(strict=True)
        except OSError as exc:
            raise WorkspaceSecurityError(
                f"Approved file does not exist or cannot be resolved: '{normalized}'"
            ) from exc

        if not resolved_source.is_relative_to(source_root):
            raise WorkspaceSecurityError(f"Source file escapes repository root: '{normalized}'")

        if not resolved_source.is_file():
            raise WorkspaceSecurityError(f"Approved path is not a regular file: '{normalized}'")

        destination = workspace_root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.parent.is_symlink():
            raise WorkspaceSecurityError(f"Destination directory is a symlink: '{normalized}'")

        resolved_dest_parent = destination.parent.resolve(strict=True)
        if not resolved_dest_parent.is_relative_to(workspace_root):
            raise WorkspaceSecurityError(f"Destination path escapes workspace: '{normalized}'")

        destination.write_bytes(resolved_source.read_bytes())
        return normalized

    @staticmethod
    def _assert_no_symlinks_along_path(root: Path, parts: tuple[str, ...]) -> None:
        current = root
        for part in parts:
            current = current / part
            if current.is_symlink():
                raise WorkspaceSecurityError(
                    f"Symlinks are not permitted when staging workspace files: '{part}'"
                )

    def validate_artifacts(
        self,
        workspace: ExecutionWorkspace,
        sandbox_result: SandboxResult,
        sensitive_file_filter: SensitiveFileFilter | None = None,
        exclude_paths: frozenset[str] = frozenset(),
    ) -> dict[str, int]:
        """Validate generated artifacts stay inside the workspace and are safe."""

        active_filter = sensitive_file_filter or self.sensitive_file_filter
        approved_artifacts: dict[str, int] = {}

        for raw_artifact, size in sandbox_result.artifacts.items():
            try:
                normalized = normalize_safe_relative_path(raw_artifact)
            except ValueError as exc:
                raise WorkspaceSecurityError(
                    f"Unsafe artifact path '{raw_artifact}': {exc}"
                ) from exc

            if normalized in exclude_paths:
                continue

            if active_filter.is_sensitive(Path(normalized)):
                raise WorkspaceSecurityError(f"Refusing sensitive artifact output: '{normalized}'")

            artifact_path = workspace.path / normalized
            if artifact_path.is_symlink():
                raise WorkspaceSecurityError(f"Artifact path cannot be a symlink: '{normalized}'")

            if artifact_path.exists():
                resolved_artifact = artifact_path.resolve(strict=True)
                if not resolved_artifact.is_relative_to(workspace.path):
                    raise WorkspaceSecurityError(f"Artifact path escapes workspace: '{normalized}'")

            approved_artifacts[normalized] = size

        return approved_artifacts
