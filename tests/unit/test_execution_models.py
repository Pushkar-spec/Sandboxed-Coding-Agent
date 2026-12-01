import pytest
from pydantic import ValidationError

from codeagent.domain.model import (
    AttemptRecord,
    EvaluationReport,
    FailureKind,
    RunResult,
    RunStatus,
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
