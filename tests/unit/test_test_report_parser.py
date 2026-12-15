
import json

import pytest

from codeagent.domain.model import TestSuiteReport
from codeagent.evaluation.test_report_parser import TestReportParser


def test_parser_handles_successful_report() -> None:
    parser = TestReportParser()

    report_data = {
        "passed": True,
        "total_tests": 2,
        "passed_tests": 2,
        "failed_tests": 0,
        "failures": [],
    }

    stdout = "CODEAGENT_TEST_REPORT:" + json.dumps(report_data)

    report = parser.parse(stdout)

    assert isinstance(report, TestSuiteReport)
    assert report.passed is True
    assert report.total_tests == 2
    assert report.passed_tests == 2
    assert report.failed_tests == 0


def test_parser_handles_failed_report() -> None:
    parser = TestReportParser()

    report_data = {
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
    }

    stdout = "CODEAGENT_TEST_REPORT:" + json.dumps(report_data)

    report = parser.parse(stdout)

    assert report.passed is False
    assert report.failed_tests == 1
    assert len(report.failures) == 1
    assert report.failures[0].test == "test_add"


def test_parser_rejects_missing_report() -> None:
    parser = TestReportParser()

    with pytest.raises(ValueError, match="exactly one test report"):
        parser.parse("Some ordinary output without a report.")


def test_parser_rejects_malformed_json() -> None:
    parser = TestReportParser()

    stdout = "CODEAGENT_TEST_REPORT:{invalid json}"

    with pytest.raises(ValueError, match="Invalid test report"):
        parser.parse(stdout)


def test_parser_rejects_inconsistent_counts() -> None:
    parser = TestReportParser()

    report_data = {
        "passed": True,
        "total_tests": 3,
        "passed_tests": 2,
        "failed_tests": 0,
        "failures": [],
    }

    stdout = "CODEAGENT_TEST_REPORT:" + json.dumps(report_data)

    with pytest.raises(ValueError, match="counts are inconsistent"):
        parser.parse(stdout)
