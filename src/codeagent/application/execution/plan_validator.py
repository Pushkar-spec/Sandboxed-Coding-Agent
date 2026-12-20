
from pathlib import PurePosixPath, PureWindowsPath

from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.domain.model import ExecutionPlan, TaskSpec


class PlanValidationError(ValueError):
    """Raised when an execution plan violates application policies."""


class PlanValidator:
    """Validates an execution plan against repository and task constraints."""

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
        allowed_files = {
            str(path).replace("\\", "/")
            for path in repository_context.relevant_files
        }

        allowed_files.update(
            str(path).replace("\\", "/")
            for path in task_spec.expected_artifacts
        )

        for step in plan.steps:
            for target_file in step.target_files:
                self._validate_safe_path(target_file)

                normalized_target = target_file.replace("\\", "/")
                if normalized_target not in allowed_files:
                    raise PlanValidationError(
                        f"Step '{step.step_id}' references an "
                        f"unauthorized file: '{target_file}'"
                    )

    @staticmethod
    def _validate_safe_path(file_path: str) -> None:
        posix_path = PurePosixPath(file_path)
        windows_path = PureWindowsPath(file_path)

        if (
            not file_path
            or posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or ".." in posix_path.parts
            or ".." in windows_path.parts
        ):
            raise PlanValidationError(
                f"Unsafe target file path: '{file_path}'"
            )
