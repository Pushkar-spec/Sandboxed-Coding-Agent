
from codeagent.domain.model import (
    FailureKind,
    RunStatus,
    RuntimeReport,
    SandboxResult,
)


class RuntimeMonitor:
    """Observe and classify sandbox execution outcomes."""

    def monitor(self, result: SandboxResult) -> RuntimeReport:
        if result.oom_killed:
            return RuntimeReport(
                sandbox_result=result,
                status=RunStatus.FAILED,
                failure_kind=FailureKind.OUT_OF_MEMORY,
                failure_message="Sandbox process was terminated due to out-of-memory.",
            )

        if result.timed_out:
            return RuntimeReport(
                sandbox_result=result,
                status=RunStatus.FAILED,
                failure_kind=FailureKind.TIMEOUT,
                failure_message="Sandbox execution exceeded the permitted timeout.",
            )

        if result.exit_code is None:
            return RuntimeReport(
                sandbox_result=result,
                status=RunStatus.FAILED,
                failure_kind=FailureKind.SANDBOX_ERROR,
                failure_message="Sandbox did not provide an exit code.",
            )

        if result.exit_code != 0:
            return RuntimeReport(
                sandbox_result=result,
                status=RunStatus.FAILED,
                failure_kind=FailureKind.EXECUTION_ERROR,
                failure_message=(
                    f"Sandbox process exited with code {result.exit_code}."
                ),
            )

        return RuntimeReport(
            sandbox_result=result,
            status=RunStatus.SUCCEEDED,
        )
