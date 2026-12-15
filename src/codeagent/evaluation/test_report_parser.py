
import json

from pydantic import ValidationError

from codeagent.domain.model import TestSuiteReport


class TestReportParser:
    """Parse structured test reports from sandbox output."""

    PREFIX = "CODEAGENT_TEST_REPORT:"

    def parse(self, stdout: str) -> TestSuiteReport:
        reports = [
            line[len(self.PREFIX):]
            for line in stdout.splitlines()
            if line.startswith(self.PREFIX)
        ]

        if len(reports) != 1:
            raise ValueError(
                "Expected exactly one test report in sandbox output."
            )

        try:
            data = json.loads(reports[0])
            report = TestSuiteReport.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError("Invalid test report.") from exc

        if report.passed_tests + report.failed_tests != report.total_tests:
            raise ValueError("Test report counts are inconsistent.")

        if report.failed_tests != len(report.failures):
            raise ValueError("Failure count does not match failure details.")

        if report.passed != (
            report.total_tests > 0 and report.failed_tests == 0
        ):
            raise ValueError("Test report status is inconsistent.")

        return report
