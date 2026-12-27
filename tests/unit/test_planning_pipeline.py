from pathlib import Path
from unittest.mock import Mock, create_autospec

import pytest

from codeagent.application.execution.execution_planner import ExecutionPlanner
from codeagent.application.execution.plan_validator import (
    PlanValidationError,
    PlanValidator,
)
from codeagent.application.execution.planning_pipeline import PlanningPipeline
from codeagent.application.execution.resource_policy import (
    ResourcePolicy,
    ResourcePolicyError,
)
from codeagent.application.repository_discovery.models import (
    RepositoryContext,
)
from codeagent.domain.model import (
    Complexity,
    ExecutionPlan,
    ExecutionStep,
    ExecutionStepType,
    PlanningResult,
    SandboxConfig,
    TaskSpec,
)


@pytest.fixture
def task_spec() -> TaskSpec:
    return TaskSpec(
        task="Implement user authentication",
        acceptance_criteria=("Users can log in",),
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


@pytest.fixture
def valid_plan() -> ExecutionPlan:
    return ExecutionPlan(
        plan_summary="Implement user authentication.",
        steps=(
            ExecutionStep(
                step_id="step_1",
                step_type=ExecutionStepType.INSPECT,
                description="Inspect existing authentication code.",
                target_files=("src/auth.py",),
                depends_on=(),
            ),
            ExecutionStep(
                step_id="step_2",
                step_type=ExecutionStepType.GENERATE,
                description="Implement the login functionality.",
                target_files=("src/login.py",),
                depends_on=("step_1",),
            ),
            ExecutionStep(
                step_id="step_3",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute the login implementation.",
                target_files=(),
                depends_on=("step_2",),
            ),
            ExecutionStep(
                step_id="step_4",
                step_type=ExecutionStepType.TEST,
                description="Run tests for the login implementation.",
                target_files=(),
                depends_on=("step_3",),
            ),
        ),
    )


@pytest.fixture
def planner_mock(valid_plan: ExecutionPlan) -> Mock:
    planner = create_autospec(
        ExecutionPlanner,
        instance=True,
    )
    planner.plan.return_value = valid_plan
    return planner  # type: ignore[no-any-return]


@pytest.fixture
def pipeline(planner_mock: Mock) -> PlanningPipeline:
    return PlanningPipeline(
        execution_planner=planner_mock,
        plan_validator=PlanValidator(),
        resource_policy=ResourcePolicy(),
    )


def test_pipeline_returns_approved_planning_result(
    pipeline: PlanningPipeline,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
    valid_plan: ExecutionPlan,
) -> None:
    sandbox_config = SandboxConfig(
        timeout_s=30,
        memory_limit_mb=512,
        cpu_limit=1.0,
        network_enabled=False,
    )

    result = pipeline.prepare(
        task_spec=task_spec,
        repository_context=repository_context,
        sandbox_config=sandbox_config,
    )

    assert isinstance(result, PlanningResult)
    assert result.plan == valid_plan
    assert result.sandbox_config == sandbox_config


def test_pipeline_rejects_unauthorized_plan(
    pipeline: PlanningPipeline,
    planner_mock: Mock,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    planner_mock.plan.return_value = ExecutionPlan(
        plan_summary="Access an unauthorized file.",
        steps=(
            ExecutionStep(
                step_id="step_1",
                step_type=ExecutionStepType.INSPECT,
                description="Inspect an unauthorized file.",
                target_files=("src/admin.py",),
                depends_on=(),
            ),
            ExecutionStep(
                step_id="step_2",
                step_type=ExecutionStepType.GENERATE,
                description="Generate.",
                target_files=("src/login.py",),
                depends_on=("step_1",),
            ),
            ExecutionStep(
                step_id="step_3",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute.",
                depends_on=("step_2",),
            ),
            ExecutionStep(
                step_id="step_4",
                step_type=ExecutionStepType.TEST,
                description="Test.",
                depends_on=("step_3",),
            ),
        ),
    )

    with pytest.raises(PlanValidationError, match="unauthorized file"):
        pipeline.prepare(
            task_spec=task_spec,
            repository_context=repository_context,
            sandbox_config=SandboxConfig(),
        )


def test_pipeline_rejects_incomplete_plan(
    pipeline: PlanningPipeline,
    planner_mock: Mock,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    planner_mock.plan.return_value = ExecutionPlan(
        plan_summary="Incomplete plan missing execute and test.",
        steps=(
            ExecutionStep(
                step_id="step_1",
                step_type=ExecutionStepType.GENERATE,
                description="Generate code.",
                target_files=("src/login.py",),
            ),
        ),
    )

    with pytest.raises(PlanValidationError, match="EXECUTE"):
        pipeline.prepare(
            task_spec=task_spec,
            repository_context=repository_context,
            sandbox_config=SandboxConfig(),
        )


def test_pipeline_rejects_excessive_resource_configuration(
    pipeline: PlanningPipeline,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    sandbox_config = SandboxConfig(timeout_s=120)

    with pytest.raises(ResourcePolicyError):
        pipeline.prepare(
            task_spec=task_spec,
            repository_context=repository_context,
            sandbox_config=sandbox_config,
        )


def test_pipeline_calls_execution_planner(
    pipeline: PlanningPipeline,
    planner_mock: Mock,
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> None:
    pipeline.prepare(
        task_spec=task_spec,
        repository_context=repository_context,
        sandbox_config=SandboxConfig(),
    )

    planner_mock.plan.assert_called_once_with(
        task_spec=task_spec,
        repository_context=repository_context,
        retry_feedback=(),
    )


def test_pipeline_derives_sandbox_config_from_complexity_profile(
    planner_mock: Mock,
    repository_context: RepositoryContext,
) -> None:
    simple_spec = TaskSpec(
        task="Implement user authentication",
        complexity=Complexity.SIMPLE,
        expected_artifacts=("src/login.py",),
    )
    pipeline = PlanningPipeline(
        execution_planner=planner_mock,
        plan_validator=PlanValidator(),
        resource_policy=ResourcePolicy(),
    )

    result = pipeline.prepare(
        task_spec=simple_spec,
        repository_context=repository_context,
    )

    assert result.sandbox_config.timeout_s == 15
    assert result.sandbox_config.memory_limit_mb == 256
    assert result.sandbox_config.cpu_limit == 0.5
    assert result.sandbox_config.network_enabled is False

    complex_spec = TaskSpec(
        task="Implement user authentication",
        complexity=Complexity.COMPLEX,
        expected_artifacts=("src/login.py",),
    )
    with pytest.raises(ResourcePolicyError, match="timeout"):
        pipeline.prepare(
            task_spec=complex_spec,
            repository_context=repository_context,
        )

    permissive_pipeline = PlanningPipeline(
        execution_planner=planner_mock,
        plan_validator=PlanValidator(),
        resource_policy=ResourcePolicy(max_timeout_s=180),
    )
    complex_result = permissive_pipeline.prepare(
        task_spec=complex_spec,
        repository_context=repository_context,
    )
    assert complex_result.sandbox_config.timeout_s == 180
