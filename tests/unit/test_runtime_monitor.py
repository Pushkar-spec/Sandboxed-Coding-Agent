
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.domain.model import (
    FailureKind,
    RunStatus,
    SandboxResult,
)


def test_monitor_successful_execution() -> None:
    monitor = RuntimeMonitor()

    result = SandboxResult(
        stdout="Hello World",
        exit_code=0,
        duration_s=1.5,
    )

    report = monitor.monitor(result)

    assert report.status == RunStatus.SUCCEEDED
    assert report.failure_kind is None
    assert report.sandbox_result == result


def test_monitor_timeout() -> None:
    monitor = RuntimeMonitor()

    result = SandboxResult(
        timed_out=True,
        duration_s=30.0,
    )

    report = monitor.monitor(result)

    assert report.status == RunStatus.FAILED
    assert report.failure_kind == FailureKind.TIMEOUT


def test_monitor_oom() -> None:
    monitor = RuntimeMonitor()

    result = SandboxResult(
        oom_killed=True,
        exit_code=137,
    )

    report = monitor.monitor(result)

    assert report.status == RunStatus.FAILED
    assert report.failure_kind == FailureKind.OUT_OF_MEMORY


def test_monitor_nonzero_exit_code() -> None:
    monitor = RuntimeMonitor()

    result = SandboxResult(
        exit_code=1,
        stderr="NameError: name 'x' is not defined",
    )

    report = monitor.monitor(result)

    assert report.status == RunStatus.FAILED
    assert report.failure_kind == FailureKind.EXECUTION_ERROR


def test_monitor_missing_exit_code() -> None:
    monitor = RuntimeMonitor()

    result = SandboxResult(
        exit_code=None,
    )

    report = monitor.monitor(result)

    assert report.status == RunStatus.FAILED
    assert report.failure_kind == FailureKind.SANDBOX_ERROR


def test_monitor_oom_takes_priority_over_timeout() -> None:
    monitor = RuntimeMonitor()

    result = SandboxResult(
        oom_killed=True,
        timed_out=True,
        exit_code=137,
    )

    report = monitor.monitor(result)

    assert report.failure_kind == FailureKind.OUT_OF_MEMORY
