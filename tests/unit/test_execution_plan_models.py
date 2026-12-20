import pytest
from pydantic import ValidationError

from codeagent.domain.model import (
    ExecutionPlan,
    ExecutionStep,
    ExecutionStepType,
)


def test_execution_step_accepts_valid_data() -> None:
    step = ExecutionStep(
        step_id="inspect_1",
        step_type=ExecutionStepType.INSPECT,
        description="Inspect authentication implementation",
        target_files=("src/auth.py",),
    )

    assert step.step_id == "inspect_1"
    assert step.step_type == ExecutionStepType.INSPECT


def test_execution_plan_accepts_valid_dependencies() -> None:
    plan = ExecutionPlan(
        plan_summary="Fix authentication bug",
        steps=(
            ExecutionStep(
                step_id="inspect",
                step_type=ExecutionStepType.INSPECT,
                description="Inspect authentication code",
            ),
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate authentication fix",
                depends_on=("inspect",),
            ),
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Run authentication tests",
                depends_on=("generate",),
            ),
        ),
    )

    assert len(plan.steps) == 3


def test_execution_plan_rejects_duplicate_step_ids() -> None:
    with pytest.raises(ValidationError, match="must be unique"):
        ExecutionPlan(
            plan_summary="Example plan",
            steps=(
                ExecutionStep(
                    step_id="step_1",
                    step_type=ExecutionStepType.INSPECT,
                    description="Inspect code",
                ),
                ExecutionStep(
                    step_id="step_1",
                    step_type=ExecutionStepType.TEST,
                    description="Run tests",
                ),
            ),
        )


def test_execution_plan_rejects_unknown_dependencies() -> None:
    with pytest.raises(ValidationError, match="Unknown dependency"):
        ExecutionPlan(
            plan_summary="Example plan",
            steps=(
                ExecutionStep(
                    step_id="step_1",
                    step_type=ExecutionStepType.TEST,
                    description="Run tests",
                    depends_on=("missing_step",),
                ),
            ),
        )


def test_execution_plan_rejects_circular_dependencies() -> None:
    with pytest.raises(ValidationError, match="dependency cycle"):
        ExecutionPlan(
            plan_summary="Example plan",
            steps=(
                ExecutionStep(
                    step_id="step_1",
                    step_type=ExecutionStepType.INSPECT,
                    description="Inspect code",
                    depends_on=("step_2",),
                ),
                ExecutionStep(
                    step_id="step_2",
                    step_type=ExecutionStepType.GENERATE,
                    description="Generate code",
                    depends_on=("step_1",),
                ),
            ),
        )


def test_execution_plan_rejects_empty_steps() -> None:
    with pytest.raises(ValidationError):
        ExecutionPlan(
            plan_summary="Empty plan",
            steps=(),
        )


def test_execution_step_rejects_invalid_step_type() -> None:
    with pytest.raises(ValidationError):
        ExecutionStep(
            step_id="step_1",
            step_type="delete_everything",
            description="Invalid operation",
        )
