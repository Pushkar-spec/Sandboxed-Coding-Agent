from codeagent.domain.model import (
    EvaluationReport,
    TestFailure,
    TestSuiteReport,
)
from codeagent.evaluation.test_suite_evaluator import TestSuiteEvaluator


def test_evaluator_accepts_successful_report() -> None:
    evaluator = TestSuiteEvaluator()

    report = TestSuiteReport(
        passed=True,
        total_tests=2,
        passed_tests=2,
        failed_tests=0,
    )

    result = evaluator.evaluate(report)

    assert isinstance(result, EvaluationReport)
    assert result.passed is True
    assert result.failed_criteria == ()


def test_evaluator_rejects_failed_report() -> None:
    evaluator = TestSuiteEvaluator()

    report = TestSuiteReport(
        passed=False,
        total_tests=2,
        passed_tests=1,
        failed_tests=1,
        failures=(
            TestFailure(
                test="test_add",
                message="Expected 5 but received 4.",
            ),
        ),
    )

    result = evaluator.evaluate(report)

    assert result.passed is False
    assert result.failed_criteria == ("All functional tests must pass.",)
    assert any("test_add" in message for message in result.feedback)


def test_evaluator_rejects_report_with_no_tests() -> None:
    evaluator = TestSuiteEvaluator()

    report = TestSuiteReport(
        passed=False,
        total_tests=0,
        passed_tests=0,
        failed_tests=0,
    )

    result = evaluator.evaluate(report)

    assert result.passed is False
    assert result.failed_criteria == ("At least one functional test must execute.",)
