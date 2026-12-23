from unittest.mock import MagicMock

import pytest

from codeagent.application.testing.test_execution_pipeline import (
    TestExecutionPipeline,
)
from codeagent.domain.model import (
    SandboxConfig,
    SandboxResult,
    TaskSpec,
    TestExecutionResult,
)


def test_pipeline_runs_components_in_correct_order() -> None:
    execution_order: list[str] = []

    test_generator = MagicMock()
    test_generator.generate.side_effect = lambda **kwargs: (
        execution_order.append("generate") or "def test_example(): pass"
    )

    validator = MagicMock()
    validator.validate.side_effect = lambda harness: execution_order.append("validate")

    runner = MagicMock()
    expected_result = TestExecutionResult(sandbox_result=SandboxResult(exit_code=0))
    runner.run.side_effect = lambda **kwargs: execution_order.append("execute") or expected_result

    pipeline = TestExecutionPipeline(
        test_generator=test_generator,
        test_harness_validator=validator,
        test_suite_runner=runner,
    )

    result = pipeline.run(
        task_spec=TaskSpec(task="Create a calculator"),
        solution_code="def add(a, b): return a + b",
        config=SandboxConfig(),
    )

    assert execution_order == ["generate", "validate", "execute"]
    assert result == expected_result


def test_pipeline_does_not_execute_when_validation_fails() -> None:
    test_generator = MagicMock()
    test_generator.generate.return_value = "invalid test harness"

    validator = MagicMock()
    validator.validate.side_effect = ValueError("Invalid test harness")

    runner = MagicMock()

    pipeline = TestExecutionPipeline(
        test_generator=test_generator,
        test_harness_validator=validator,
        test_suite_runner=runner,
    )

    with pytest.raises(ValueError, match="Invalid test harness"):
        pipeline.run(
            task_spec=TaskSpec(task="Create a calculator"),
            solution_code="def add(a, b): return a + b",
            config=SandboxConfig(),
        )

    runner.run.assert_not_called()
