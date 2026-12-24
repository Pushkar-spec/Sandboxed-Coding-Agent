from codeagent.domain.model import (
    ExecutionReport,
    RetryFeedback,
)


class RetryFeedbackBuilder:
    """Build bounded retry feedback from a failed execution report."""

    MAX_TEST_FAILURE_CHARS = 500

    def build(
        self,
        report: ExecutionReport,
        attempt_number: int,
    ) -> RetryFeedback:
        """Convert an execution report into structured retry feedback."""

        if report.status.value == "succeeded":
            raise ValueError("Retry feedback cannot be built from a successful execution.")

        sandbox_result = report.sandbox_result
        test_report = report.test_report
        evaluation_report = report.evaluation_report

        failed_tests: tuple[str, ...] = ()

        if test_report is not None:
            failed_tests = tuple(
                (f"{failure.test}: {failure.message}")[: self.MAX_TEST_FAILURE_CHARS]
                for failure in test_report.failures[:5]
            )

        failed_criteria: tuple[str, ...] = ()

        if evaluation_report is not None:
            failed_criteria = evaluation_report.failed_criteria[:5]

        return RetryFeedback(
            attempt_number=attempt_number,
            failure_kind=report.failure_kind,
            failure_message=(
                report.error_message
                or self._get_step_error(report)
                or self._get_runtime_error(report)
            ),
            stdout_excerpt=(
                sandbox_result.stdout[-1000:] if sandbox_result and sandbox_result.stdout else None
            ),
            stderr_excerpt=(
                sandbox_result.stderr[-1500:] if sandbox_result and sandbox_result.stderr else None
            ),
            failed_tests=failed_tests,
            failed_criteria=failed_criteria,
        )

    @staticmethod
    def _get_step_error(report: ExecutionReport) -> str | None:
        for step in report.step_results:
            if step.error_message:
                return step.error_message

        return None

    @staticmethod
    def _get_runtime_error(report: ExecutionReport) -> str | None:
        for step in report.step_results:
            runtime_report = step.runtime_report

            if runtime_report and runtime_report.failure_message:
                return runtime_report.failure_message

        return None
