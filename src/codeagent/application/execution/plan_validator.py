from pathlib import Path

from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.domain.model import (
    ExecutionPlan,
    ExecutionStepType,
    TaskSpec,
)


class PlanValidationError(ValueError):
    """Raised when an execution plan violates application policies."""


class PlanValidator:
    """Validates an execution plan against repository and task constraints."""

    def __init__(
        self,
        sensitive_file_filter: SensitiveFileFilter | None = None,
    ) -> None:
        self.sensitive_file_filter = (
            sensitive_file_filter if sensitive_file_filter is not None else SensitiveFileFilter()
        )

    def validate(
        self,
        plan: ExecutionPlan,
        task_spec: TaskSpec,
        repository_context: RepositoryContext,
    ) -> ExecutionPlan:
        self._validate_target_files(
            plan=plan,
            task_spec=task_spec,
            repository_context=repository_context,
        )

        return plan

    def _validate_target_files(
        self,
        plan: ExecutionPlan,
        task_spec: TaskSpec,
        repository_context: RepositoryContext,
    ) -> None:
        has_explicit_permissions = bool(
            repository_context.discovered_files
            or repository_context.readable_files
            or repository_context.modifiable_files
            or repository_context.file_contents
            or repository_context.read_failures
        )

        if has_explicit_permissions:
            readable_candidates: tuple[Path, ...] = (
                repository_context.readable_files or repository_context.modifiable_files
            )
            modifiable_candidates: tuple[Path, ...] = (
                repository_context.modifiable_files
                if repository_context.modifiable_files
                else (
                    tuple(file.path for file in repository_context.file_contents)
                    if not repository_context.discovered_files
                    else ()
                )
            )
        else:
            # Backward compatibility for minimal test fixtures that supply only relevant_files.
            readable_candidates = repository_context.relevant_files
            modifiable_candidates = repository_context.relevant_files

        allowed_readable = self._build_safe_allowlist(readable_candidates)
        allowed_modifiable = self._build_safe_allowlist(modifiable_candidates)
        allowed_new_outputs = self._build_safe_allowlist(task_spec.expected_artifacts)

        for step in plan.steps:
            for target_file in step.target_files:
                normalized_target = self._validate_safe_path(target_file)

                if self.sensitive_file_filter.is_sensitive(Path(normalized_target)):
                    raise PlanValidationError(
                        f"Step '{step.step_id}' references an unauthorized file: '{target_file}'"
                    )

                if step.step_type == ExecutionStepType.INSPECT:
                    if normalized_target not in allowed_readable:
                        raise PlanValidationError(
                            f"Step '{step.step_id}' references an unauthorized file: "
                            f"'{target_file}'"
                        )
                elif normalized_target not in (allowed_modifiable | allowed_new_outputs):
                    raise PlanValidationError(
                        f"Step '{step.step_id}' references an unauthorized file: '{target_file}'"
                    )

    def _build_safe_allowlist(
        self,
        candidates: tuple[str | Path, ...],
    ) -> set[str]:
        """Build a validated, non-sensitive relative-path allowlist."""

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
    def _validate_safe_path(file_path: str) -> str:
        try:
            return normalize_safe_relative_path(file_path)
        except ValueError as exc:
            raise PlanValidationError(str(exc)) from exc
