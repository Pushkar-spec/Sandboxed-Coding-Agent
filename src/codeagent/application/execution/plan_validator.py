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


class PlanSecurityError(PlanValidationError):
    """Raised when an execution plan references unsafe or unauthorized file paths."""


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
        self._validate_required_stages(plan)
        self._validate_target_files(
            plan=plan,
            task_spec=task_spec,
            repository_context=repository_context,
        )

        return plan

    @staticmethod
    def _validate_required_stages(plan: ExecutionPlan) -> None:
        """Enforce mandatory coding stages and valid ordering dependencies."""

        if not plan.steps:
            raise PlanValidationError("Execution plan must contain at least one step.")

        by_type: dict[ExecutionStepType, list[str]] = {
            step_type: [] for step_type in ExecutionStepType
        }
        depends_map: dict[str, tuple[str, ...]] = {}

        for step in plan.steps:
            by_type[step.step_type].append(step.step_id)
            depends_map[step.step_id] = step.depends_on

        for required_type in (
            ExecutionStepType.GENERATE,
            ExecutionStepType.EXECUTE,
            ExecutionStepType.TEST,
        ):
            matching = by_type[required_type]
            if not matching:
                raise PlanValidationError(
                    f"Execution plan must include a {required_type.value.upper()} step."
                )
            if len(matching) > 1:
                raise PlanValidationError(
                    f"Execution plan must contain exactly one {required_type.value.upper()} step."
                )

        generate_id = by_type[ExecutionStepType.GENERATE][0]
        execute_id = by_type[ExecutionStepType.EXECUTE][0]
        test_id = by_type[ExecutionStepType.TEST][0]

        def ancestors_of(step_id: str) -> set[str]:
            seen: set[str] = set()
            stack = list(depends_map[step_id])
            while stack:
                dep = stack.pop()
                if dep not in seen:
                    seen.add(dep)
                    stack.extend(depends_map.get(dep, ()))
            return seen

        generate_ancestors = ancestors_of(generate_id)
        execute_ancestors = ancestors_of(execute_id)
        test_ancestors = ancestors_of(test_id)

        for inspect_id in by_type[ExecutionStepType.INSPECT]:
            if inspect_id not in generate_ancestors:
                raise PlanValidationError(
                    f"GENERATE step '{generate_id}' must depend on INSPECT step '{inspect_id}'."
                )

        if generate_id not in execute_ancestors:
            raise PlanValidationError(
                f"EXECUTE step '{execute_id}' must depend on GENERATE step '{generate_id}'."
            )

        if execute_id not in test_ancestors:
            raise PlanValidationError(
                f"TEST step '{test_id}' must depend on EXECUTE step '{execute_id}'."
            )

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
            if step.step_type == ExecutionStepType.GENERATE:
                if len(step.target_files) != 1:
                    raise PlanValidationError(
                        "GENERATE step must target exactly one repository file."
                    )
            for target_file in step.target_files:
                normalized_target = self._validate_safe_path(target_file)

                if self.sensitive_file_filter.is_sensitive(Path(normalized_target)):
                    raise PlanSecurityError(
                        f"Step '{step.step_id}' references an unauthorized file: '{target_file}'"
                    )

                if step.step_type == ExecutionStepType.INSPECT:
                    if normalized_target not in allowed_readable:
                        raise PlanSecurityError(
                            f"Step '{step.step_id}' references an unauthorized file: "
                            f"'{target_file}'"
                        )
                elif normalized_target not in (allowed_modifiable | allowed_new_outputs):
                    raise PlanSecurityError(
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
            raise PlanSecurityError(str(exc)) from exc
