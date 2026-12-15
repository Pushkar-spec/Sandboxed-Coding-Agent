from codeagent.domain.model import (
    EvaluationReport,
    SandboxResult,
    TaskSpec,
)
from codeagent.evaluation.evaluator import Evaluator


def test_evaluation_passes_when_execution_and_artifacts_succeed() -> None:
    """Pass when execution succeeds and expected artifacts exist."""
    spec = TaskSpec(
        task="Generate a CSV file",
        expected_artifacts=(".csv",),
    )
    result = SandboxResult(
        exit_code=0,
        artifacts={"output.csv": 1024},
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result)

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
    report = evaluator.evaluate(spec, result)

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
    report = evaluator.evaluate(spec, result)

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
    report = evaluator.evaluate(spec, result)

    assert report.passed is False
    assert len(report.failed_criteria) >= 2


def test_evaluation_passes_when_no_artifacts_are_required() -> None:
    """Pass when execution succeeds and no artifacts are expected."""
    spec = TaskSpec(task="Print Hello World")
    result = SandboxResult(
        exit_code=0,
    )

    evaluator = Evaluator()
    report = evaluator.evaluate(spec, result)

    assert report.passed is True
    assert report.failed_criteria == ()


def test_evaluator_preserves_feedback_from_both_evaluators() -> None:
    """Preserve feedback and failed criteria from both evaluators."""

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
        ) -> EvaluationReport:
            return EvaluationReport(
                passed=False,
                feedback=("Artifact evaluation failed.",),
                failed_criteria=("CSV file must exist.",),
            )

    evaluator = Evaluator(
        process_evaluator=FakeProcessEvaluator(),
        artifact_evaluator=FakeArtifactEvaluator(),
    )

    report = evaluator.evaluate(
        TaskSpec(task="Generate CSV"),
        SandboxResult(exit_code=1),
    )

    assert report.passed is False
    assert "Process evaluation failed." in report.feedback
    assert "Artifact evaluation failed." in report.feedback
    assert "Execution must succeed." in report.failed_criteria
    assert "CSV file must exist." in report.failed_criteria
