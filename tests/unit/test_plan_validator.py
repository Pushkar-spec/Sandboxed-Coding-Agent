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
            ExecutionStep(
                step_id="step_2",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute generated authentication code.",
                target_files=(),
                depends_on=("step_1",),
            ),
            ExecutionStep(
                step_id="step_3",
                step_type=ExecutionStepType.TEST,
                description="Run tests against authentication code.",
                target_files=(),
                depends_on=("step_2",),
            ),
        ),
    )


def test_validator_accepts_authorized_files(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    for target in ("src/app.py", "src/auth.py"):
        plan = create_plan((target,))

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
            ExecutionStep(
                step_id="step_2",
                step_type=ExecutionStepType.GENERATE,
                description="Generate code.",
                target_files=("src/login.py",),
                depends_on=("step_1",),
            ),
            ExecutionStep(
                step_id="step_3",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute code.",
                depends_on=("step_2",),
            ),
            ExecutionStep(
                step_id="step_4",
                step_type=ExecutionStepType.TEST,
                description="Test code.",
                depends_on=("step_3",),
            ),
        ),
    )

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        validator.validate(inspect_new_artifact_plan, task_spec, context)


def test_validator_accepts_inspect_generate_execute_test_plan(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = ExecutionPlan(
        plan_summary="Inspect, generate, execute, and test.",
        steps=(
            ExecutionStep(
                step_id="inspect",
                step_type=ExecutionStepType.INSPECT,
                description="Inspect auth.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate login.",
                target_files=("src/login.py",),
                depends_on=("inspect",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Run code.",
                depends_on=("generate",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Run tests.",
                depends_on=("execute",),
            ),
        ),
    )

    assert validator.validate(plan, task_spec, repository_context) == plan


def test_validator_rejects_missing_generate_execute_or_test(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    missing_generate = ExecutionPlan(
        plan_summary="Missing generate.",
        steps=(
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("execute",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="GENERATE"):
        validator.validate(missing_generate, task_spec, repository_context)

    missing_execute = ExecutionPlan(
        plan_summary="Missing execute.",
        steps=(
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("generate",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="EXECUTE"):
        validator.validate(missing_execute, task_spec, repository_context)

    missing_test = ExecutionPlan(
        plan_summary="Missing test.",
        steps=(
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
                depends_on=("generate",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="TEST"):
        validator.validate(missing_test, task_spec, repository_context)


def test_validator_rejects_missing_stage_dependencies_and_duplicates(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    execute_without_generate_dep = ExecutionPlan(
        plan_summary="Execute does not depend on generate.",
        steps=(
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("execute",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="EXECUTE step .* must depend on GENERATE"):
        validator.validate(execute_without_generate_dep, task_spec, repository_context)

    test_without_execute_dep = ExecutionPlan(
        plan_summary="Test does not depend on execute.",
        steps=(
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
                depends_on=("generate",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("generate",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="TEST step .* must depend on EXECUTE"):
        validator.validate(test_without_execute_dep, task_spec, repository_context)

    duplicate_generate = ExecutionPlan(
        plan_summary="Duplicate generate steps.",
        steps=(
            ExecutionStep(
                step_id="gen_1",
                step_type=ExecutionStepType.GENERATE,
                description="Generate 1.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="gen_2",
                step_type=ExecutionStepType.GENERATE,
                description="Generate 2.",
                target_files=("src/app.py",),
                depends_on=("gen_1",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
                depends_on=("gen_2",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("execute",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="exactly one GENERATE"):
        validator.validate(duplicate_generate, task_spec, repository_context)

    unconnected_inspect = ExecutionPlan(
        plan_summary="Inspect not wired before generate.",
        steps=(
            ExecutionStep(
                step_id="inspect",
                step_type=ExecutionStepType.INSPECT,
                description="Inspect auth.",
                target_files=("src/auth.py",),
            ),
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate login.",
                target_files=("src/login.py",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
                depends_on=("generate",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("execute",),
            ),
        ),
    )
    with pytest.raises(PlanValidationError, match="must depend on INSPECT"):
        validator.validate(unconnected_inspect, task_spec, repository_context)


def test_generate_step_requires_exactly_one_target(
    validator: PlanValidator,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    plan = ExecutionPlan(
        plan_summary="Fix calculator",
        steps=(
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate solution",
                target_files=(),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute solution",
                depends_on=("generate",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Test solution",
                depends_on=("execute",),
            ),
        ),
    )

    with pytest.raises(PlanValidationError, match="exactly one"):
        validator.validate(plan, task_spec, repository_context)
