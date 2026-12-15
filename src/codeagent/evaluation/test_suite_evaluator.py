from codeagent.domain.model import EvaluationReport, TestSuiteReport


class TestSuiteEvaluator:
    __test__ = False
    """Evaluate generated code using functional test results."""

    def evaluate(self, report: TestSuiteReport) -> EvaluationReport:
        if report.total_tests == 0:
            return EvaluationReport(
                passed=False,
                feedback=("No functional tests were executed.",),
                failed_criteria=("At least one functional test must execute.",),
            )

        if report.passed:
            return EvaluationReport(
                passed=True,
                feedback=(f"All {report.total_tests} functional tests passed.",),
            )

        feedback = [(f"{report.passed_tests} out of {report.total_tests} functional tests passed.")]

        for failure in report.failures:
            feedback.append(f"{failure.test}: {failure.message}")

        return EvaluationReport(
            passed=False,
            feedback=tuple(feedback),
            failed_criteria=("All functional tests must pass.",),
        )
