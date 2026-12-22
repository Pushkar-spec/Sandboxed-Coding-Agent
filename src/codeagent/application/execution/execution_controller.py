from dataclasses import dataclass
from pathlib import Path

from codeagent.application.code_generator import CodeGenerator
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.application.testing.test_execution_pipeline import (
    TestExecutionPipeline,
)
from codeagent.domain.model import (
    EvaluationReport,
    ExecutionReport,
    ExecutionStep,
    ExecutionStepResult,
    ExecutionStepStatus,
    ExecutionStepType,
    PlanningResult,
    RunStatus,
    RuntimeReport,
    TaskSpec,
    TestSuiteReport,
)
from codeagent.domain.ports import Sandbox
from codeagent.evaluation.evaluator import Evaluator
from codeagent.evaluation.test_report_parser import TestReportParser


@dataclass
class _ExecutionState:
    repository_context: RepositoryContext
    solution_code: str | None = None
    runtime_report: RuntimeReport | None = None
    test_report: TestSuiteReport | None = None
    evaluation_report: EvaluationReport | None = None


class ExecutionController:
    """Coordinate execution of a validated coding plan."""

    def __init__(
        self,
        code_generator: CodeGenerator,
        sandbox: Sandbox,
        runtime_monitor: RuntimeMonitor,
        test_execution_pipeline: TestExecutionPipeline,
        test_report_parser: TestReportParser,
        evaluator: Evaluator,
        content_reader: FileContentReader,
        sensitive_file_filter: SensitiveFileFilter,
    ) -> None:
        self.code_generator = code_generator
        self.sandbox = sandbox
        self.runtime_monitor = runtime_monitor
        self.test_execution_pipeline = test_execution_pipeline
        self.test_report_parser = test_report_parser
        self.evaluator = evaluator
        self.content_reader = content_reader
        self.sensitive_file_filter = sensitive_file_filter

    def execute(
        self,
        task_spec: TaskSpec,
        planning_result: PlanningResult,
        repository_context: RepositoryContext,
    ) -> ExecutionReport:
        """Execute a validated plan and return a structured report."""
        raise NotImplementedError

    def _generate_solution(
        self,
        task_spec: TaskSpec,
        repository_context: RepositoryContext,
    ) -> str:
        """Generate solution code for the given task."""

        return self.code_generator.generate(task_spec, repository_context)

    def _execute_solution(
        self,
        solution_code: str,
        planning_result: PlanningResult,
        repository_context: RepositoryContext,
    ) -> RuntimeReport:
        """Execute generated solution code inside the sandbox."""

        sandbox_result = self.sandbox.run(
            code=solution_code,
            workdir=repository_context.root,
            config=planning_result.sandbox_config,
        )

        return self.runtime_monitor.monitor(sandbox_result)

    def _execute_tests(
        self,
        task_spec: TaskSpec,
        solution_code: str,
        planning_result: PlanningResult,
    ) -> TestSuiteReport:
        """Generate, validate and execute tests for the solution."""

        sandbox_result = self.test_execution_pipeline.run(
            task_spec=task_spec,
            solution_code=solution_code,
            config=planning_result.sandbox_config,
        )

        return self.test_report_parser.parse(sandbox_result.stdout)

    def _evaluate_solution(
        self,
        task_spec: TaskSpec,
        runtime_report: RuntimeReport,
        test_report: TestSuiteReport,
    ) -> EvaluationReport:
        """Evaluate execution, artifacts and functional test results."""

        return self.evaluator.evaluate(
            spec=task_spec,
            result=runtime_report.sandbox_result,
            test_report=test_report,
        )

    def _execute_step(
        self,
        step: ExecutionStep,
        task_spec: TaskSpec,
        planning_result: PlanningResult,
        repository_context: RepositoryContext,
        state: _ExecutionState,
    ) -> ExecutionStepResult:
        """Execute an individual step from the execution plan."""

        if step.step_type == ExecutionStepType.GENERATE:
            state.solution_code = self._generate_solution(
                task_spec=task_spec, repository_context=state.repository_context
            )

            return ExecutionStepResult(
                step_id=step.step_id,
                status=ExecutionStepStatus.SUCCEEDED,
                output="Solution code generated successfully.",
            )

        if step.step_type == ExecutionStepType.EXECUTE:
            if state.solution_code is None:
                raise ValueError("Cannot execute because solution code has not been generated.")

            runtime_report = self._execute_solution(
                solution_code=state.solution_code,
                planning_result=planning_result,
                repository_context=state.repository_context,
            )

            state.runtime_report = runtime_report

            return ExecutionStepResult(
                step_id=step.step_id,
                status=(
                    ExecutionStepStatus.SUCCEEDED
                    if runtime_report.status == RunStatus.SUCCEEDED
                    else ExecutionStepStatus.FAILED
                ),
                output=runtime_report.sandbox_result.stdout,
                error_message=runtime_report.failure_message,
                runtime_report=runtime_report,
            )

        if step.step_type == ExecutionStepType.TEST:
            if state.solution_code is None:
                raise ValueError("Cannot run tests because solution code has not been generated.")

            if state.runtime_report is None:
                raise ValueError("Cannot run tests because execution has not completed.")

            if state.runtime_report.status != RunStatus.SUCCEEDED:
                raise ValueError("Cannot run tests because solution execution failed.")

            test_report = self._execute_tests(
                task_spec=task_spec,
                solution_code=state.solution_code,
                planning_result=planning_result,
            )

            state.test_report = test_report

            return ExecutionStepResult(
                step_id=step.step_id,
                status=(
                    ExecutionStepStatus.SUCCEEDED
                    if test_report.passed
                    else ExecutionStepStatus.FAILED
                ),
                output=(f"{test_report.passed_tests}/{test_report.total_tests} tests passed."),
                error_message=(
                    "; ".join(
                        f"{failure.test}: {failure.message}" for failure in test_report.failures
                    )
                    if not test_report.passed
                    else None
                ),
            )

        if step.step_type == ExecutionStepType.INSPECT:
            state.repository_context = self._inspect_repository(
                step=step,
                repository_context=state.repository_context,
            )

            return ExecutionStepResult(
                step_id=step.step_id,
                status=ExecutionStepStatus.SUCCEEDED,
                output=(
                    f"Repository Inspection completed. "
                    f"{len(state.repository_context.file_contents)} Files available in context. "
                ),
            )

        raise NotImplementedError(f"Step type {step.step_type} is not implemented yet.")

    def _inspect_repository(
        self,
        step: ExecutionStep,
        repository_context: RepositoryContext,
    ) -> RepositoryContext:
        """Read requested repository files and update the context."""

        safe_paths: list[Path] = []

        for target in step.target_files:
            relative_path = Path(target)

            if self.sensitive_file_filter.is_sensitive(relative_path):
                continue

            safe_paths.append(relative_path)

        read_result = self.content_reader.read(
            root=repository_context.root,
            paths=tuple(safe_paths),
        )

        existing_contents = {file.path: file for file in repository_context.file_contents}

        for file in read_result.files:
            existing_contents[file.path] = file

        return repository_context.model_copy(
            update={
                "file_contents": tuple(existing_contents.values()),
                "read_failures": (repository_context.read_failures + read_result.failures),
            }
        )
