import pytest
from pydantic import ValidationError

from codeagent.domain.model import (
    AttemptRecord,
    EvaluationReport,
    ExecutionReport,
    ExecutionStepResult,
    ExecutionStepStatus,
    FailureKind,
    RetryFeedback,
    RunResult,
    RunStatus,
    RuntimeReport,
    SandboxResult,
    TaskSpec,
)


def test_evaluation_report_passed() -> None:
    report = EvaluationReport(
        passed=True,
        feedback=("All checks passed.",),
    )

    assert report.passed is True
    assert report.failed_criteria == ()


def test_evaluation_report_failed() -> None:
    report = EvaluationReport(
        passed=False,
        feedback=("Prime check failed for 1.",),
        failed_criteria=("Handle input 1 correctly",),
    )

    assert report.passed is False
    assert len(report.failed_criteria) == 1


def test_attempt_record_stores_execution_failure() -> None:
    attempt = AttemptRecord(
        attempt_number=1,
        generated_code="print(10 / 0)",
        sandbox_result=SandboxResult(
            stdout="",
            stderr="ZeroDivisionError",
            exit_code=1,
        ),
        failure_kind=FailureKind.EXECUTION_ERROR,
        failure_message="Code execution failed.",
    )

    assert attempt.attempt_number == 1
    assert attempt.failure_kind == FailureKind.EXECUTION_ERROR
    assert attempt.sandbox_result is not None
    assert attempt.sandbox_result.exit_code == 1


def test_attempt_number_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        AttemptRecord(attempt_number=0)


def test_run_result_stores_attempt_history() -> None:
    task_spec = TaskSpec(task="Build a calculator.")

    first_attempt = AttemptRecord(
        attempt_number=1,
        generated_code="print(10 / 0)",
        failure_kind=FailureKind.EXECUTION_ERROR,
    )

    second_attempt = AttemptRecord(
        attempt_number=2,
        generated_code="print(10 + 0)",
        evaluation=EvaluationReport(passed=True),
    )

    result = RunResult(
        task_spec=task_spec,
        status=RunStatus.SUCCEEDED,
        attempts=(first_attempt, second_attempt),
        final_code="print(10 + 0)",
    )

    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 2
    assert result.attempts[0].failure_kind == FailureKind.EXECUTION_ERROR
    assert result.attempts[1].evaluation is not None
    assert result.attempts[1].evaluation.passed is True


def test_execution_step_result_defaults_to_pending() -> None:
    result = ExecutionStepResult(step_id="S1")

    assert result.status == ExecutionStepStatus.PENDING
    assert result.output is None
    assert result.runtime_report is None


def test_execution_step_result_success() -> None:
    result = ExecutionStepResult(
        step_id="S1",
        status=ExecutionStepStatus.SUCCEEDED,
        output="Repository inspected successfully.",
    )

    assert result.status == ExecutionStepStatus.SUCCEEDED
    assert result.output is not None


def test_execution_step_result_failure() -> None:
    result = ExecutionStepResult(
        step_id="S2",
        status=ExecutionStepStatus.FAILED,
        error_message="Code generation failed.",
    )

    assert result.status == ExecutionStepStatus.FAILED
    assert result.error_message == "Code generation failed."


def test_execution_step_result_with_runtime_report() -> None:
    runtime_report = RuntimeReport(
        sandbox_result=SandboxResult(
            exit_code=1,
            stderr="Execution failed",
        ),
        status=RunStatus.FAILED,
        failure_kind=FailureKind.EXECUTION_ERROR,
    )

    result = ExecutionStepResult(
        step_id="S3",
        status=ExecutionStepStatus.FAILED,
        runtime_report=runtime_report,
    )

    assert result.runtime_report == runtime_report


def test_execution_report_success() -> None:
    report = ExecutionReport(
        plan_summary="Implement and test login API",
        status=RunStatus.SUCCEEDED,
        step_results=(
            ExecutionStepResult(
                step_id="S1",
                status=ExecutionStepStatus.SUCCEEDED,
            ),
            ExecutionStepResult(
                step_id="S2",
                status=ExecutionStepStatus.SUCCEEDED,
            ),
        ),
    )

    assert report.status == RunStatus.SUCCEEDED
    assert len(report.step_results) == 2


def test_execution_report_failure_with_blocked_step() -> None:
    report = ExecutionReport(
        plan_summary="Implement and test login API",
        status=RunStatus.FAILED,
        step_results=(
            ExecutionStepResult(
                step_id="S1",
                status=ExecutionStepStatus.SUCCEEDED,
            ),
            ExecutionStepResult(
                step_id="S2",
                status=ExecutionStepStatus.FAILED,
                error_message="Execution timed out.",
            ),
            ExecutionStepResult(
                step_id="S3",
                status=ExecutionStepStatus.BLOCKED,
                error_message="Dependency S2 failed.",
            ),
        ),
    )

    assert report.status == RunStatus.FAILED
    assert report.step_results[2].status == ExecutionStepStatus.BLOCKED


def test_retry_feedback_stores_failure_details() -> None:
    feedback = RetryFeedback(
        attempt_number=1,
        failure_kind=FailureKind.EXECUTION_ERROR,
        failure_message="TypeError occurred",
        stdout_excerpt="Starting execution",
        stderr_excerpt="TypeError: unsupported operand",
        failed_tests=("test_addition",),
        failed_criteria=("Addition must return the correct result",),
    )

    assert feedback.attempt_number == 1
    assert feedback.failure_kind == FailureKind.EXECUTION_ERROR
    assert feedback.failure_message == "TypeError occurred"
    assert feedback.failed_tests == ("test_addition",)


def test_retry_feedback_has_empty_defaults() -> None:
    feedback = RetryFeedback(attempt_number=1)

    assert feedback.failure_kind is None
    assert feedback.failure_message is None
    assert feedback.stdout_excerpt is None
    assert feedback.stderr_excerpt is None
    assert feedback.failed_tests == ()
    assert feedback.failed_criteria == ()


def test_retry_feedback_rejects_non_positive_attempt_number() -> None:
    with pytest.raises(ValidationError):
        RetryFeedback(attempt_number=0)


def test_retry_feedback_rejects_too_many_failed_tests() -> None:
    with pytest.raises(ValidationError):
        RetryFeedback(
            attempt_number=1,
            failed_tests=(
                "test_1",
                "test_2",
                "test_3",
                "test_4",
                "test_5",
                "test_6",
            ),
        )


def test_retry_feedback_rejects_oversized_error_message() -> None:
    with pytest.raises(ValidationError):
        RetryFeedback(
            attempt_number=1,
            failure_message="x" * 1001,
        )
