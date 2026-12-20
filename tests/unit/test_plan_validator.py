
from pathlib import Path

import pytest

from codeagent.application.execution.plan_validator import (
    PlanValidationError,
    PlanValidator,
)
from codeagent.application.repository_discovery.models import (
    RepositoryContext,
)
from codeagent.domain.model import (
    ExecutionPlan,
    ExecutionStep,
    ExecutionStepType,
    TaskSpec,
)


@pytest.fixture
def validator() -> PlanValidator:
    return PlanValidator()


@pytest.fixture
def task_spec() -> TaskSpec:
    return TaskSpec(
        task="Implement user authentication",
        acceptance_criteria=["Users can log in"],
        expected_artifacts=("src/login.py",),
    )


@pytest.fixture
def repository_context() -> RepositoryContext:
    return RepositoryContext(
        root=Path("project"),
        task="Implement user authentication",
        relevant_files=(
            Path("src/app.py"),
            Path("src/auth.py"),
        ),
        file_contents=(),
        read_failures=(),
    )


def create_plan(target_files: tuple[str, ...]) -> ExecutionPlan:
    return ExecutionPlan(
        plan_summary="Implement and test authentication.",
        steps=(
            ExecutionStep(
                step_id="step_1",
                step_type=ExecutionStepType.GENERATE,
                description="Implement authentication.",
                target_files=target_files,
                depends_on=(),
            ),
        ),
    )


def test_validator_accepts_authorized_files(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = create_plan(("src/app.py", "src/auth.py"))

    result = validator.validate(plan, task_spec, repository_context)

    assert result == plan


def test_validator_accepts_expected_artifacts(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = create_plan(("src/login.py",))

    result = validator.validate(plan, task_spec, repository_context)

    assert result == plan


def test_validator_rejects_unauthorized_file(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = create_plan(("src/admin.py",))

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        validator.validate(plan, task_spec, repository_context)


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../secrets.txt",
        "../../outside/file.py",
        "/etc/passwd",
        "C:\\Users\\admin\\secret.txt",
        "D:secret.txt",
    ],
)
def test_validator_rejects_unsafe_paths(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
    unsafe_path: str,
) -> None:
    plan = create_plan((unsafe_path,))

    with pytest.raises(PlanValidationError, match="Unsafe target file path"):
        validator.validate(plan, task_spec, repository_context)


def test_validator_normalizes_windows_path(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = create_plan(("src\\auth.py",))

    result = validator.validate(plan, task_spec, repository_context)

    assert result == plan


def test_validator_rejects_file_not_in_allowlist(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = create_plan(("src/unknown.py",))

    with pytest.raises(PlanValidationError):
        validator.validate(plan, task_spec, repository_context)
