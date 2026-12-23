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


def test_validator_rejects_sensitive_file_even_if_present_in_context(
    validator: PlanValidator,
    task_spec: TaskSpec,
) -> None:
    context = RepositoryContext(
        root=Path("project"),
        task="Implement user authentication",
        discovered_files=(Path("src/app.py"), Path(".env")),
        relevant_files=(Path("src/app.py"), Path(".env")),
        readable_files=(Path("src/app.py"),),
        modifiable_files=(Path("src/app.py"),),
    )
    plan = create_plan((".env",))

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        validator.validate(plan, task_spec, context)


def test_validator_rejects_discovered_only_file_not_authorized_for_modification(
    validator: PlanValidator,
    task_spec: TaskSpec,
) -> None:
    context = RepositoryContext(
        root=Path("project"),
        task="Implement user authentication",
        discovered_files=(Path("src/app.py"), Path("src/secrets_helper.py")),
        readable_files=(Path("src/app.py"),),
        modifiable_files=(Path("src/app.py"),),
    )
    plan = create_plan(("src/secrets_helper.py",))

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        validator.validate(plan, task_spec, context)


def test_validator_rejects_undeclared_new_file(
    validator: PlanValidator,
    repository_context: RepositoryContext,
) -> None:
    task_spec = TaskSpec(
        task="Implement user authentication",
        expected_artifacts=("src/login.py",),
    )
    plan = create_plan(("src/new_unapproved.py",))

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        validator.validate(plan, task_spec, repository_context)


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "src/../src/app.py",
        "src\\..\\src\\app.py",
        "./src/app.py",
        "src//app.py",
        "src/app.py/",
        "\\\\server\\share\\file.py",
        "src/\x00app.py",
    ],
)
def test_validator_rejects_traversal_and_normalization_bypasses(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
    unsafe_path: str,
) -> None:
    plan = create_plan((unsafe_path,))

    with pytest.raises(PlanValidationError, match="Unsafe target file path"):
        validator.validate(plan, task_spec, repository_context)


def test_validator_does_not_authorize_unsafe_allowlist_entries(
    validator: PlanValidator,
) -> None:
    task_spec = TaskSpec(
        task="Update config",
        expected_artifacts=("src/../src/new_file.py", ".env"),
    )
    context = RepositoryContext(
        root=Path("project"),
        task="Update config",
        relevant_files=(Path("src/../src/app.py"), Path(".env")),
    )

    for target in ("src/app.py", "src/new_file.py", ".env"):
        with pytest.raises(PlanValidationError):
            validator.validate(create_plan((target,)), task_spec, context)


def test_validator_separates_inspect_readable_from_new_expected_artifacts(
    validator: PlanValidator,
) -> None:
    task_spec = TaskSpec(
        task="Add login module",
        expected_artifacts=("src/login.py",),
    )
    context = RepositoryContext(
        root=Path("project"),
        task="Add login module",
        discovered_files=(Path("src/app.py"),),
        readable_files=(Path("src/app.py"),),
        modifiable_files=(Path("src/app.py"),),
    )
    inspect_new_artifact_plan = ExecutionPlan(
        plan_summary="Try inspecting uncreated artifact.",
        steps=(
            ExecutionStep(
                step_id="step_1",
                step_type=ExecutionStepType.INSPECT,
                description="Inspect new file.",
                target_files=("src/login.py",),
            ),
        ),
    )

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        validator.validate(inspect_new_artifact_plan, task_spec, context)
