from __future__ import annotations

import contextlib
import hashlib
import os
import stat
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.domain.model import ExecutionPlan, ExecutionStepType


class FileApplicationError(Exception):
    """Base exception for repository file application failures."""


class FileApplicationConflictError(FileApplicationError):
    """Raised when the target file changed externally before application."""


class FileApplicationSecurityError(FileApplicationError):
    """Raised when target path validation or authorization fails."""


@dataclass(frozen=True)
class FileSnapshot:
    """Immutable baseline snapshot of a single existing repository file."""

    target_path: str
    original_bytes: bytes
    original_sha256: str


class RepositoryFileApplier:
    """Capture baseline snapshots and atomically apply validated generated code."""

    def __init__(
        self,
        sensitive_file_filter: SensitiveFileFilter | None = None,
    ) -> None:
        self.sensitive_file_filter = (
            sensitive_file_filter if sensitive_file_filter is not None else SensitiveFileFilter()
        )

    def capture_snapshot(
        self,
        repository_root: Path,
        target_file: str,
        *,
        repository_context: RepositoryContext | None = None,
        plan: ExecutionPlan | None = None,
        authorized_targets: Iterable[str | Path] | None = None,
    ) -> FileSnapshot:
        """Validate target safety and capture its baseline bytes and SHA-256."""

        normalized_target, resolved_target = self._validate_and_resolve_existing_file(
            repository_root=repository_root,
            raw_target=target_file,
            repository_context=repository_context,
            plan=plan,
            authorized_targets=authorized_targets,
        )

        try:
            original_bytes = resolved_target.read_bytes()
        except OSError as exc:
            raise FileApplicationError(
                f"Failed to read target file '{normalized_target}': {exc}"
            ) from exc

        return FileSnapshot(
            target_path=normalized_target,
            original_bytes=original_bytes,
            original_sha256=_sha256_hex(original_bytes),
        )

    def apply(
        self,
        repository_root: Path,
        snapshot: FileSnapshot,
        generated_code: str,
        *,
        repository_context: RepositoryContext | None = None,
        plan: ExecutionPlan | None = None,
        authorized_targets: Iterable[str | Path] | None = None,
    ) -> None:
        """Verify baseline hash and atomically apply generated code with rollback."""

        if not isinstance(generated_code, str) or not generated_code.strip():
            raise FileApplicationError("Generated code cannot be empty.")

        normalized_target, resolved_target = self._validate_and_resolve_existing_file(
            repository_root=repository_root,
            raw_target=snapshot.target_path,
            repository_context=repository_context,
            plan=plan,
            authorized_targets=authorized_targets,
            missing_as_conflict=True,
        )

        try:
            current_bytes = resolved_target.read_bytes()
        except OSError as exc:
            raise FileApplicationConflictError(
                f"Failed to verify current state of '{normalized_target}': {exc}"
            ) from exc

        current_sha256 = _sha256_hex(current_bytes)
        if current_sha256 != snapshot.original_sha256:
            raise FileApplicationConflictError(
                f"Refusing to overwrite '{normalized_target}' because it was modified "
                f"after baseline snapshot capture (expected sha256={snapshot.original_sha256}, "
                f"found {current_sha256})."
            )

        encoded_bytes = generated_code.encode("utf-8")
        try:
            original_mode: int | None = stat.S_IMODE(resolved_target.stat().st_mode)
        except OSError:
            original_mode = None

        temp_path: Path | None = None
        try:
            temp_path = self._write_temp_file(
                directory=resolved_target.parent,
                base_name=resolved_target.name,
                payload=encoded_bytes,
                mode=original_mode,
            )
            os.replace(temp_path, resolved_target)
            temp_path = None
            self._verify_written_bytes(resolved_target, encoded_bytes)
        except Exception as exc:
            try:
                self._restore_original(
                    target_path=resolved_target,
                    snapshot=snapshot,
                    original_mode=original_mode,
                )
            except Exception as rollback_exc:
                raise FileApplicationError(
                    f"Failed to apply code to '{normalized_target}' ({exc}); "
                    f"rollback also failed: {rollback_exc}"
                ) from exc
            raise FileApplicationError(
                f"Failed to apply code to '{normalized_target}': {exc}"
            ) from exc
        finally:
            if temp_path is not None and temp_path.exists():
                with contextlib.suppress(OSError):
                    temp_path.unlink()

    def _validate_and_resolve_existing_file(
        self,
        *,
        repository_root: Path,
        raw_target: str,
        repository_context: RepositoryContext | None,
        plan: ExecutionPlan | None,
        authorized_targets: Iterable[str | Path] | None,
        missing_as_conflict: bool = False,
    ) -> tuple[str, Path]:
        try:
            normalized = normalize_safe_relative_path(raw_target)
        except ValueError as exc:
            raise FileApplicationSecurityError(str(exc)) from exc

        relative_path = Path(normalized)
        if self.sensitive_file_filter.is_sensitive(relative_path):
            raise FileApplicationSecurityError(f"Refusing sensitive target file '{normalized}'.")

        if plan is not None:
            self._assert_authorized_by_plan(plan, normalized)

        if repository_context is not None:
            self._assert_authorized_by_context(repository_root, repository_context, normalized)

        if authorized_targets is not None:
            allowed = self._build_allowlist(authorized_targets)
            if normalized not in allowed:
                raise FileApplicationSecurityError(
                    f"Target file '{normalized}' is not in the authorized allowlist."
                )

        try:
            resolved_root = repository_root.resolve(strict=True)
        except OSError as exc:
            raise FileApplicationSecurityError(
                f"Repository root does not exist or cannot be resolved: {exc}"
            ) from exc

        if not resolved_root.is_dir():
            raise FileApplicationSecurityError("Repository root is not a directory.")

        self._assert_no_symlinks_along_path(repository_root, relative_path.parts)
        if repository_root != resolved_root:
            self._assert_no_symlinks_along_path(resolved_root, relative_path.parts)

        candidate = resolved_root / relative_path
        if not candidate.exists():
            if missing_as_conflict:
                raise FileApplicationConflictError(
                    f"Target file '{normalized}' no longer exists before application."
                )
            raise FileApplicationSecurityError(
                f"Target file '{normalized}' does not exist in repository."
            )

        if candidate.is_symlink():
            raise FileApplicationSecurityError(
                f"Symlink target files are not permitted: '{normalized}'."
            )

        try:
            resolved_target = candidate.resolve(strict=True)
        except OSError as exc:
            raise FileApplicationSecurityError(
                f"Target file '{normalized}' could not be resolved safely: {exc}"
            ) from exc

        if not resolved_target.is_relative_to(resolved_root):
            raise FileApplicationSecurityError(
                f"Target file '{normalized}' escapes repository root."
            )

        if not resolved_target.is_file():
            raise FileApplicationSecurityError(f"Target path '{normalized}' is not a regular file.")

        return normalized, resolved_target

    def _assert_authorized_by_plan(
        self,
        plan: ExecutionPlan,
        normalized_target: str,
    ) -> None:
        generate_steps = [
            step for step in plan.steps if step.step_type == ExecutionStepType.GENERATE
        ]
        if len(generate_steps) != 1 or len(generate_steps[0].target_files) != 1:
            raise FileApplicationSecurityError(
                "Execution plan must specify exactly one GENERATE target file."
            )

        try:
            plan_target = normalize_safe_relative_path(generate_steps[0].target_files[0])
        except ValueError as exc:
            raise FileApplicationSecurityError(str(exc)) from exc

        if plan_target != normalized_target:
            raise FileApplicationSecurityError(
                f"Target file '{normalized_target}' does not match validated plan target "
                f"'{plan_target}'."
            )

    def _assert_authorized_by_context(
        self,
        repository_root: Path,
        repository_context: RepositoryContext,
        normalized_target: str,
    ) -> None:
        try:
            if repository_context.root.resolve(strict=True) != repository_root.resolve(strict=True):
                raise FileApplicationSecurityError(
                    "Repository context root does not match target repository root."
                )
        except OSError as exc:
            raise FileApplicationSecurityError(
                f"Could not verify repository root match: {exc}"
            ) from exc

        has_explicit_permissions = bool(
            repository_context.discovered_files
            or repository_context.readable_files
            or repository_context.modifiable_files
            or repository_context.file_contents
            or repository_context.read_failures
        )
        if has_explicit_permissions:
            candidates: tuple[Path, ...] = (
                repository_context.modifiable_files
                if repository_context.modifiable_files
                else (
                    tuple(file.path for file in repository_context.file_contents)
                    if not repository_context.discovered_files
                    else ()
                )
            )
        else:
            candidates = repository_context.relevant_files

        allowed = self._build_allowlist(candidates)
        if normalized_target not in allowed:
            raise FileApplicationSecurityError(
                f"Target file '{normalized_target}' is not authorized for modification."
            )

    def _build_allowlist(self, candidates: Iterable[str | Path]) -> set[str]:
        allowed: set[str] = set()
        for candidate in candidates:
            try:
                normalized = normalize_safe_relative_path(candidate)
            except ValueError:
                continue
            if self.sensitive_file_filter.is_sensitive(Path(normalized)):
                continue
            allowed.add(normalized)
        return allowed

    @staticmethod
    def _assert_no_symlinks_along_path(root: Path, parts: tuple[str, ...]) -> None:
        current = root
        for part in parts:
            current = current / part
            if current.is_symlink():
                raise FileApplicationSecurityError(
                    f"Symlinks are not permitted along target path: '{part}'."
                )

    @staticmethod
    def _write_temp_file(
        *,
        directory: Path,
        base_name: str,
        payload: bytes,
        mode: int | None,
    ) -> Path:
        fd, raw_temp_path = tempfile.mkstemp(
            prefix=f".{base_name}.",
            suffix=".tmp",
            dir=directory,
        )
        temp_path = Path(raw_temp_path)
        try:
            handle = os.fdopen(fd, "wb")
        except BaseException:
            with contextlib.suppress(OSError):
                os.close(fd)
            with contextlib.suppress(OSError):
                temp_path.unlink()
            raise

        try:
            with handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            if mode is not None:
                os.chmod(temp_path, mode)
        except BaseException:
            with contextlib.suppress(OSError):
                temp_path.unlink()
            raise

        return temp_path

    @staticmethod
    def _verify_written_bytes(target_path: Path, expected_bytes: bytes) -> None:
        actual_bytes = target_path.read_bytes()
        if actual_bytes != expected_bytes:
            raise FileApplicationError(
                "Written target file content did not match generated payload."
            )

    def _restore_original(
        self,
        *,
        target_path: Path,
        snapshot: FileSnapshot,
        original_mode: int | None,
    ) -> None:
        if target_path.exists() and not target_path.is_symlink():
            try:
                if target_path.read_bytes() == snapshot.original_bytes:
                    return
            except OSError:
                pass

        restore_temp: Path | None = None
        try:
            restore_temp = self._write_temp_file(
                directory=target_path.parent,
                base_name=f"{target_path.name}.rollback",
                payload=snapshot.original_bytes,
                mode=original_mode,
            )
            os.replace(restore_temp, target_path)
            restore_temp = None
        finally:
            if restore_temp is not None and restore_temp.exists():
                with contextlib.suppress(OSError):
                    restore_temp.unlink()

        restored_bytes = target_path.read_bytes()
        if _sha256_hex(restored_bytes) != snapshot.original_sha256:
            raise FileApplicationError("Restored file SHA-256 verification failed.")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
