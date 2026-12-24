import pytest

from codeagent.application.execution.retry_feedback_builder import (
    RetryFeedbackBuilder,
)
from codeagent.domain.model import (
    EvaluationReport,
    EvaluationStatus,
    ExecutionReport,
    ExecutionStepResult,
    ExecutionStepStatus,
    FailureKind,
    RunStatus,
    SandboxResult,
    TestFailure,
    TestSuiteReport,
)


def create_builder() -> RetryFeedbackBuilder:
    return RetryFeedbackBuilder()


def create_failed_report() -> ExecutionReport:
    return ExecutionReport(
        plan_summary="Implement login endpoint",
        status=RunStatus.FAILED,
        error_message="Execution failed",
        failure_kind=FailureKind.EXECUTION_ERROR,
        sandbox_result=SandboxResult(
            stdout="Program output",
            stderr="TypeError: missing password",
        ),
        test_report=TestSuiteReport(
            passed=False,
            total_tests=2,
            passed_tests=1,
            failed_tests=1,
            failures=(
                TestFailure(
                    test="test_login",
                    message="Expected status 200",
                ),
            ),
        ),
        evaluation_status=EvaluationStatus.FAILED,
        evaluation_report=EvaluationReport(
            passed=False,
            failed_criteria=("Login endpoint returns JWT",),
        ),
    )


def test_builds_feedback_from_failed_execution() -> None:
    builder = create_builder()

    feedback = builder.build(
        report=create_failed_report(),
        attempt_number=1,
    )

    assert feedback.attempt_number == 1
    assert feedback.failure_kind == FailureKind.EXECUTION_ERROR
    assert feedback.failure_message == "Execution failed"
    assert feedback.stdout_excerpt == "Program output"
    assert feedback.stderr_excerpt == "TypeError: missing password"
    assert feedback.failed_tests == ("test_login: Expected status 200",)
    assert feedback.failed_criteria == ("Login endpoint returns JWT",)


def test_rejects_successful_execution_report() -> None:
    builder = create_builder()

    report = create_failed_report()
    report.status = RunStatus.SUCCEEDED

    with pytest.raises(ValueError):
        builder.build(report=report, attempt_number=1)


def test_uses_step_error_when_top_level_error_is_missing() -> None:
    builder = create_builder()

    report = create_failed_report()
    report.error_message = None
    report.step_results = (
        ExecutionStepResult(
            step_id="step_1",
            status=ExecutionStepStatus.FAILED,
            error_message="Generation failed",
        ),
    )

    feedback = builder.build(report=report, attempt_number=1)

    assert feedback.failure_message == "Generation failed"


def test_truncates_sandbox_output() -> None:
    builder = create_builder()

    report = create_failed_report()
    report.sandbox_result = SandboxResult(
        stdout="A" * 2000,
        stderr="B" * 2000,
    )

    feedback = builder.build(report=report, attempt_number=1)

    assert feedback.stdout_excerpt == "A" * 1000
    assert feedback.stderr_excerpt == "B" * 1500
