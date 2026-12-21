
import pytest
from pydantic import ValidationError

from codeagent.domain.model import (
    FailureKind,
    RunStatus,
    RuntimeReport,
    SandboxResult,
)


def test_runtime_report_success() -> None:
    sandbox_result = SandboxResult(
        stdout="Hello World",
        exit_code=0,
        duration_s=1.5,
    )

    report = RuntimeReport(
        sandbox_result=sandbox_result,
        status=RunStatus.SUCCEEDED,
    )

    assert report.status == RunStatus.SUCCEEDED
    assert report.sandbox_result.exit_code == 0
    assert report.failure_kind is None
    assert report.failure_message is None


def test_runtime_report_timeout() -> None:
    sandbox_result = SandboxResult(
        stderr="Execution timed out",
        timed_out=True,
        duration_s=30.0,
    )

    report = RuntimeReport(
        sandbox_result=sandbox_result,
        status=RunStatus.FAILED,
        failure_kind=FailureKind.TIMEOUT,
        failure_message="Execution exceeded timeout.",
    )

    assert report.status == RunStatus.FAILED
    assert report.failure_kind == FailureKind.TIMEOUT
    assert report.sandbox_result.timed_out is True


def test_runtime_report_oom() -> None:
    sandbox_result = SandboxResult(
        oom_killed=True,
        exit_code=None,
    )

    report = RuntimeReport(
        sandbox_result=sandbox_result,
        status=RunStatus.FAILED,
        failure_kind=FailureKind.OUT_OF_MEMORY,
    )

    assert report.failure_kind == FailureKind.OUT_OF_MEMORY
    assert report.sandbox_result.oom_killed is True


def test_runtime_report_preserves_sandbox_result() -> None:
    sandbox_result = SandboxResult(
        stdout="output",
        stderr="warning",
        exit_code=0,
        duration_s=2.5,
        artifacts={"result.py": 120},
    )

    report = RuntimeReport(
        sandbox_result=sandbox_result,
        status=RunStatus.SUCCEEDED,
    )

    assert report.sandbox_result == sandbox_result


def test_runtime_report_rejects_invalid_status() -> None:
    with pytest.raises(ValidationError):
        RuntimeReport(
            sandbox_result=SandboxResult(),
            status="unknown",  # type: ignore[arg-type]
        )
