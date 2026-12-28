from codeagent.domain.model import (
    EvaluationReport,
    SandboxResult,
    TaskSpec,
    TestFailure,
    TestSuiteReport,
)
from codeagent.evaluation.evaluator import Evaluator


def successful_test_report() -> TestSuiteReport:
    """Return a report representing successful functional tests."""
    return TestSuiteReport(
        passed=True,
        total_tests=2,
        passed_tests=2,
        failed_tests=0,
    )


def test_evaluation_passes_when_execution_and_artifacts_succeed() -> None:
    """Pass when execution, artifacts, and functional tests succeed."""
    spec = TaskSpec(
        task="Generate a CSV file",
        expected_artifacts=(".csv",),
    )
    result = SandboxResult(
        exit_code=0,
        artifacts={"output.csv": 1024},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result, successful_test_report())

    assert report.passed is True
    assert report.failed_criteria == ()


def test_evaluation_fails_when_execution_fails() -> None:
    """Fail when generated code exits with an error."""
    spec = TaskSpec(task="Run a Python program")
    result = SandboxResult(
        exit_code=1,
        stderr="RuntimeError: Something went wrong",
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result, successful_test_report())

    assert report.passed is False
    assert report.failed_criteria
    assert any("RuntimeError" in message for message in report.feedback)


def test_evaluation_fails_when_expected_artifact_is_missing() -> None:
    """Fail when execution succeeds but an expected artifact is missing."""
    spec = TaskSpec(
        task="Generate a CSV file",
        expected_artifacts=(".csv",),
    )
    result = SandboxResult(
        exit_code=0,
        artifacts={"output.txt": 100},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result, successful_test_report())

    assert report.passed is False
    assert report.failed_criteria


def test_evaluation_fails_when_execution_and_artifact_both_fail() -> None:
    """Fail when execution fails and the expected artifact is missing."""
    spec = TaskSpec(
        task="Generate a CSV file",
        expected_artifacts=(".csv",),
    )
    result = SandboxResult(
        exit_code=1,
        stderr="Execution failed",
        artifacts={},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result, successful_test_report())

    assert report.passed is False
    assert len(report.failed_criteria) >= 2


def test_evaluation_passes_when_no_artifacts_are_required() -> None:
    """Pass when execution succeeds and no artifacts are expected."""
    spec = TaskSpec(task="Print Hello World")
    result = SandboxResult(exit_code=0)

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result, successful_test_report())

    assert report.passed is True
    assert report.failed_criteria == ()


def test_evaluator_preserves_feedback_from_all_evaluators() -> None:
    """Preserve feedback and failed criteria from all three evaluators."""

    class FakeProcessEvaluator:
        def evaluate(self, result: SandboxResult) -> EvaluationReport:
            return EvaluationReport(
                passed=False,
                feedback=("Process evaluation failed.",),
                failed_criteria=("Execution must succeed.",),
            )

    class FakeArtifactEvaluator:
        def evaluate(
            self,
            spec: TaskSpec,
            result: SandboxResult,
            proposed_files: tuple[str, ...] = (),     
        ) -> EvaluationReport:
            return EvaluationReport(
                passed=False,
                feedback=("Artifact evaluation failed.",),
                failed_criteria=("CSV file must exist.",),
            )

    class FakeTestSuiteEvaluator:
        def evaluate(self, report: TestSuiteReport) -> EvaluationReport:
            return EvaluationReport(
                passed=True,
                feedback=("Functional tests passed.",),
            )

    evaluator = Evaluator(
        process_evaluator=FakeProcessEvaluator(),
        artifact_evaluator=FakeArtifactEvaluator(),
        test_suite_evaluator=FakeTestSuiteEvaluator(),
    )

    report = evaluator.evaluate(
        TaskSpec(task="Generate CSV"),
        SandboxResult(exit_code=1),
        successful_test_report(),
    )

    assert report.passed is False
    assert "Process evaluation failed." in report.feedback
    assert "Artifact evaluation failed." in report.feedback
    assert "Functional tests passed." in report.feedback
    assert "Execution must succeed." in report.failed_criteria
    assert "CSV file must exist." in report.failed_criteria


def test_evaluation_fails_when_functional_tests_fail() -> None:
    """Fail when at least one functional test fails."""
    failed_report = TestSuiteReport(
        passed=False,
        total_tests=2,
        passed_tests=1,
        failed_tests=1,
        failures=(
            TestFailure(
                test="test_add_negative_numbers",
                message="Expected -5 but received 5.",
            ),
        ),
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(
        TaskSpec(task="Implement an addition function"),
        SandboxResult(exit_code=0),
        failed_report,
    )

    assert report.passed is False
    assert "All functional tests must pass." in report.failed_criteria
    assert any("test_add_negative_numbers" in message for message in report.feedback)


def test_evaluation_fails_when_no_functional_tests_execute() -> None:
    """Fail when the test suite executes zero tests."""
    empty_report = TestSuiteReport(
        passed=False,
        total_tests=0,
        passed_tests=0,
        failed_tests=0,
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(
        TaskSpec(task="Implement an addition function"),
        SandboxResult(exit_code=0),
        empty_report,
    )

    assert report.passed is False
    assert "At least one functional test must execute." in report.failed_criteria


def test_evaluation_passes_when_all_three_evaluators_pass() -> None:
    """Pass when process, artifact, and functional tests all succeed."""
    spec = TaskSpec(
        task="Generate a CSV file",
        expected_artifacts=(".csv",),
    )
    result = SandboxResult(
        exit_code=0,
        artifacts={"output.csv": 1024},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result, successful_test_report())

    assert report.passed is True
    assert report.failed_criteria == ()


def test_evaluation_passes_when_expected_file_is_a_proposed_target() -> None:
    """Pass when the expected file is a proposed target, not a sandbox artifact."""
    spec = TaskSpec(
        task="Fix calculator.py",
        expected_artifacts=(".py",),
    )
    result = SandboxResult(
        exit_code=0,
        artifacts={},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(
        spec,
        result,
        successful_test_report(),
        proposed_files=("calculator.py",),
    )

    assert report.passed is True
    assert report.failed_criteria == ()


def test_evaluation_fails_when_proposed_target_does_not_match_expected_artifact() -> None:
    """Fail when neither sandbox artifacts nor proposed targets match the expectation."""
    spec = TaskSpec(
        task="Generate a CSV file",
        expected_artifacts=(".csv",),
    )
    result = SandboxResult(
        exit_code=0,
        artifacts={},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(
        spec,
        result,
        successful_test_report(),
        proposed_files=("calculator.py",),
    )

    assert report.passed is False
    assert report.failed_criteria
