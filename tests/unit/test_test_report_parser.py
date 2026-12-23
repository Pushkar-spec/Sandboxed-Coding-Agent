import json

import pytest

from codeagent.domain.model import SandboxResult, TestExecutionResult, TestSuiteReport
from codeagent.evaluation.test_report_parser import TestReportParser


def make_execution_result(
    report_data: dict[str, object] | None = None,
    *,
    stdout: str = "",
    exit_code: int | None = 0,
    timed_out: bool = False,
    oom_killed: bool = False,
    duplicate_reports: bool = False,
    report_error: str | None = None,
) -> TestExecutionResult:
    return TestExecutionResult(
        sandbox_result=SandboxResult(
            stdout=stdout,
            exit_code=exit_code,
            timed_out=timed_out,
            oom_killed=oom_killed,
        ),
        raw_report=json.dumps(report_data) if report_data is not None else None,
        duplicate_reports=duplicate_reports,
        report_error=report_error,
    )


def test_parser_handles_successful_trusted_report() -> None:
    parser = TestReportParser()

    execution = make_execution_result(
        {
            "passed": True,
            "total_tests": 2,
            "passed_tests": 2,
            "failed_tests": 0,
            "failures": [],
        },
        stdout="diagnostic solution output",
    )

    report = parser.parse(execution)

    assert isinstance(report, TestSuiteReport)
    assert report.passed is True
    assert report.total_tests == 2
    assert report.passed_tests == 2
    assert report.failed_tests == 0


def test_parser_handles_failed_trusted_report() -> None:
    parser = TestReportParser()

    execution = make_execution_result(
        {
            "passed": False,
            "total_tests": 2,
            "passed_tests": 1,
            "failed_tests": 1,
            "failures": [
                {
                    "test": "test_add",
                    "message": "Expected 5 but received 4.",
                }
            ],
        },
        exit_code=1,
    )

    report = parser.parse(execution)

    assert report.passed is False
    assert report.failed_tests == 1
    assert len(report.failures) == 1
    assert report.failures[0].test == "test_add"


def test_parser_rejects_missing_report_even_with_exit_code_zero() -> None:
    parser = TestReportParser()
    execution = make_execution_result(report_data=None, stdout="ok", exit_code=0)

    with pytest.raises(ValueError, match="none was produced"):
        parser.parse(execution)


def test_parser_rejects_malformed_json() -> None:
    parser = TestReportParser()
    execution = TestExecutionResult(
        sandbox_result=SandboxResult(exit_code=0),
        raw_report="{invalid json}",
    )

    with pytest.raises(ValueError, match="Invalid test report"):
        parser.parse(execution)


def test_parser_rejects_duplicate_reports() -> None:
    parser = TestReportParser()
    payload = json.dumps(
        {
            "passed": True,
            "total_tests": 1,
            "passed_tests": 1,
            "failed_tests": 0,
            "failures": [],
        }
    )

    with pytest.raises(ValueError, match="Duplicate"):
        parser.parse(make_execution_result(duplicate_reports=True, report_data={"passed": True}))

    with pytest.raises(ValueError, match="exactly one test report"):
        parser.parse(f"{payload}\n{payload}")


def test_parser_rejects_inconsistent_counts() -> None:
    parser = TestReportParser()

    execution = make_execution_result(
        {
            "passed": True,
            "total_tests": 3,
            "passed_tests": 2,
            "failed_tests": 0,
            "failures": [],
        }
    )

    with pytest.raises(ValueError, match="counts are inconsistent"):
        parser.parse(execution)


def test_parser_ignores_fake_stdout_report_strings() -> None:
    parser = TestReportParser()
    fake_stdout = "CODEAGENT_TEST_REPORT:" + json.dumps(
        {
            "passed": True,
            "total_tests": 1,
            "passed_tests": 1,
            "failed_tests": 0,
            "failures": [],
        }
    )

    # Without a trusted report file, fake stdout does not pass even with exit_code=0.
    with pytest.raises(ValueError, match="none was produced"):
        parser.parse(make_execution_result(report_data=None, stdout=fake_stdout, exit_code=0))

    # Passing raw stdout directly is also rejected.
    with pytest.raises(ValueError, match="not trusted"):
        parser.parse(fake_stdout)

    # Passing a raw SandboxResult is also rejected.
    with pytest.raises(ValueError, match="not a trusted test report channel"):
        parser.parse(SandboxResult(stdout=fake_stdout, exit_code=0))


def test_parser_synthesizes_authoritative_report_on_host() -> None:
    parser = TestReportParser()
    execution = TestExecutionResult(
        sandbox_result=SandboxResult(exit_code=0, stdout="CODEAGENT_TEST_REPORT:{fake}"),
        expected_tests=("test_add", "test_sub"),
        raw_report=json.dumps(
            {
                "format": "pytest_outcomes_v1",
                "tampered": False,
                "pytest_exit_code": 0,
                "runner_error": None,
                "cases": [
                    {"name": "test_add[1]", "outcome": "passed", "message": ""},
                    {"name": "test_sub", "outcome": "passed", "message": ""},
                ],
            }
        ),
    )

    report = parser.parse(execution)
    assert report.passed is True
    assert report.total_tests == 2
    assert report.passed_tests == 2
    assert report.failed_tests == 0


def test_parser_rejects_incomplete_test_execution_when_expected_test_missing() -> None:
    parser = TestReportParser()
    execution = TestExecutionResult(
        sandbox_result=SandboxResult(exit_code=0),
        expected_tests=("test_add", "test_sub"),
        raw_report=json.dumps(
            {
                "format": "pytest_outcomes_v1",
                "tampered": False,
                "pytest_exit_code": 0,
                "runner_error": None,
                "cases": [
                    {"name": "test_add", "outcome": "passed", "message": ""},
                ],
            }
        ),
    )

    with pytest.raises(ValueError, match="missing expected tests: test_sub"):
        parser.parse(execution)


def test_parser_treats_skipped_or_tampered_outcomes_as_failure() -> None:
    parser = TestReportParser()

    skipped = TestExecutionResult(
        sandbox_result=SandboxResult(exit_code=0),
        expected_tests=("test_add",),
        raw_report=json.dumps(
            {
                "format": "pytest_outcomes_v1",
                "tampered": False,
                "pytest_exit_code": 0,
                "runner_error": None,
                "cases": [
                    {"name": "test_add", "outcome": "skipped", "message": "skipped by code"},
                ],
            }
        ),
    )
    report = parser.parse(skipped)
    assert report.passed is False
    assert report.failed_tests == 1

    tampered = TestExecutionResult(
        sandbox_result=SandboxResult(exit_code=0),
        expected_tests=("test_add",),
        raw_report=json.dumps(
            {
                "format": "pytest_outcomes_v1",
                "tampered": True,
                "pytest_exit_code": 0,
                "runner_error": None,
                "cases": [
                    {"name": "test_add", "outcome": "passed", "message": ""},
                ],
            }
        ),
    )
    with pytest.raises(ValueError, match="tampered"):
        parser.parse(tampered)
