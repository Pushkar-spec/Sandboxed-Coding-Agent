import json
from typing import Any

from pydantic import ValidationError

from codeagent.domain.model import (
    SandboxResult,
    TestExecutionResult,
    TestFailure,
    TestSuiteReport,
)


class TestReportParser:
    """Build and validate authoritative test reports on the host."""

    UNTRUSTED_STDOUT_PREFIX = "CODEAGENT_TEST_REPORT:"

    def parse(self, source: TestExecutionResult | SandboxResult | str) -> TestSuiteReport:
        if isinstance(source, SandboxResult):
            raise ValueError("Sandbox stdout alone is not a trusted test report channel.")

        if isinstance(source, TestExecutionResult):
            if source.sandbox_result.timed_out:
                raise ValueError("Test execution timed out.")

            if source.sandbox_result.oom_killed:
                raise ValueError("Test execution was terminated due to memory exhaustion.")

            if source.sandbox_result.exit_code is None:
                raise ValueError("Test execution did not produce an exit code.")

            if source.duplicate_reports:
                raise ValueError("Duplicate test reports detected.")

            if source.report_error is not None:
                raise ValueError(source.report_error)

            if not source.raw_report:
                raise ValueError("Expected a trusted test report, but none was produced.")

            return self._parse_payload(
                raw_json=source.raw_report,
                expected_tests=source.expected_tests,
                sandbox_exit_code=source.sandbox_result.exit_code,
            )

        return self._parse_payload(
            raw_json=source,
            expected_tests=(),
            sandbox_exit_code=None,
        )

    def _parse_payload(
        self,
        *,
        raw_json: str,
        expected_tests: tuple[str, ...],
        sandbox_exit_code: int | None,
    ) -> TestSuiteReport:
        stripped = raw_json.strip()

        if not stripped:
            raise ValueError("Expected a non-empty test report.")

        if stripped.startswith(self.UNTRUSTED_STDOUT_PREFIX):
            raise ValueError("Stdout-prefixed test reports are not trusted.")

        try:
            decoder = json.JSONDecoder()
            data, end_idx = decoder.raw_decode(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid test report.") from exc

        if stripped[end_idx:].strip():
            raise ValueError("Expected exactly one test report.")

        if isinstance(data, dict) and data.get("format") == "pytest_outcomes_v1":
            return self._synthesize_host_report(
                data=data,
                expected_tests=expected_tests,
                sandbox_exit_code=sandbox_exit_code,
            )

        try:
            report = TestSuiteReport.model_validate(data)
        except ValidationError as exc:
            raise ValueError("Invalid test report.") from exc

        if report.passed_tests + report.failed_tests != report.total_tests:
            raise ValueError("Test report counts are inconsistent.")

        if report.failed_tests != len(report.failures):
            raise ValueError("Failure count does not match failure details.")

        if report.passed != (report.total_tests > 0 and report.failed_tests == 0):
            raise ValueError("Test report status is inconsistent.")

        return report

    def _synthesize_host_report(
        self,
        *,
        data: dict[str, Any],
        expected_tests: tuple[str, ...],
        sandbox_exit_code: int | None,
    ) -> TestSuiteReport:
        """Compute the authoritative TestSuiteReport on the host from raw outcomes."""

        if data.get("tampered") is True:
            raise ValueError("Duplicate or tampered test report detected.")

        runner_error = data.get("runner_error")
        if runner_error is not None:
            raise ValueError(str(runner_error))

        raw_cases = data.get("cases")
        if not isinstance(raw_cases, list):
            raise ValueError("Invalid test outcomes: 'cases' must be a list.")

        pytest_exit_code = data.get("pytest_exit_code")
        if not isinstance(pytest_exit_code, int):
            raise ValueError("Invalid test outcomes: missing integer pytest_exit_code.")

        passed_tests = 0
        failed_tests = 0
        failures: list[TestFailure] = []
        executed_base_names: set[str] = set()

        for case in raw_cases:
            if not isinstance(case, dict):
                raise ValueError("Invalid test case entry in test outcomes.")

            name = case.get("name")
            outcome = case.get("outcome")
            message = case.get("message", "")

            if (
                not isinstance(name, str)
                or not name
                or outcome not in ("passed", "failed", "skipped")
                or not isinstance(message, str)
            ):
                raise ValueError("Invalid test case entry in test outcomes.")

            executed_base_names.add(name.split("[", 1)[0])

            if outcome == "passed":
                passed_tests += 1
            else:
                failed_tests += 1
                failures.append(TestFailure(test=name, message=message))

        if expected_tests:
            missing = [
                test_name for test_name in expected_tests if test_name not in executed_base_names
            ]
            if missing:
                raise ValueError(
                    f"Test execution was incomplete; missing expected tests: {', '.join(missing)}"
                )

        total_tests = passed_tests + failed_tests
        if total_tests == 0:
            raise ValueError("No tests were executed.")

        if failed_tests == 0 and (
            pytest_exit_code != 0 or (sandbox_exit_code is not None and sandbox_exit_code != 0)
        ):
            raise ValueError("Test runner exited abnormally despite zero recorded failures.")

        passed = (
            failed_tests == 0
            and total_tests > 0
            and pytest_exit_code == 0
            and (sandbox_exit_code is None or sandbox_exit_code == 0)
        )

        return TestSuiteReport(
            passed=passed,
            total_tests=total_tests,
            passed_tests=passed_tests,
            failed_tests=failed_tests,
            failures=tuple(failures),
        )
