from codeagent.domain.model import EvaluationReport, SandboxResult, TaskSpec, TestSuiteReport
from codeagent.evaluation.artifact_evaluator import ArtifactEvaluator
from codeagent.evaluation.process_evaluator import ProcessEvaluator
from codeagent.evaluation.test_suite_evaluator import TestSuiteEvaluator


class Evaluator:
    """Combine individual evaluation checks into one final report."""

    def __init__(
        self,
        process_evaluator: ProcessEvaluator | None = None,
        artifact_evaluator: ArtifactEvaluator | None = None,
        test_suite_evaluator: TestSuiteEvaluator | None = None,
    ) -> None:
        self.process_evaluator = process_evaluator or ProcessEvaluator()
        self.artifact_evaluator = artifact_evaluator or ArtifactEvaluator()
        self.test_suite_evaluator = test_suite_evaluator or TestSuiteEvaluator()

    def evaluate(
        self,
        spec: TaskSpec,
        result: SandboxResult,
        test_report: TestSuiteReport,
        proposed_files: tuple[str, ...] = (),
    ) -> EvaluationReport:
        process_report = self.process_evaluator.evaluate(result)
        artifact_report = self.artifact_evaluator.evaluate(spec, result, proposed_files=proposed_files)
        test_suite_report = self.test_suite_evaluator.evaluate(test_report)

        reports = (process_report, artifact_report, test_suite_report)

        return EvaluationReport(
            passed=all(report.passed for report in reports),
            feedback=tuple(message for report in reports for message in report.feedback),
            failed_criteria=tuple(
                criterion for report in reports for criterion in report.failed_criteria
            ),
        )
