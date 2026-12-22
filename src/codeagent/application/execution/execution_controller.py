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
    """Maintain information throughout an execution."""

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

        state = _ExecutionState(
            repository_context=repository_context,
        )

        execution_plan = planning_result.plan

        pending_steps = list(execution_plan.steps)

        step_results: dict[str, ExecutionStepResult] = {}

        # Process steps while unresolved steps remain.
        while pending_steps:
            progress_made = False

            for step in pending_steps.copy():
                # Retrieve the results of this step's dependencies.
                dependency_results = [
                    step_results.get(dependency) for dependency in step.depends_on
                ]

                # Check whether any dependency failed or was blocked.
                failed_dependency = any(
                    result is not None
                    and result.status
                    in (
                        ExecutionStepStatus.FAILED,
                        ExecutionStepStatus.BLOCKED,
                    )
                    for result in dependency_results
                )

                if failed_dependency:
                    step_results[step.step_id] = ExecutionStepResult(
                        step_id=step.step_id,
                        status=ExecutionStepStatus.BLOCKED,
                        error_message=("A required dependency failed or was blocked."),
                    )

                    pending_steps.remove(step)
                    progress_made = True
                    continue

                # A step is ready only when all dependencies succeeded.
                dependencies_succeeded = all(
                    result is not None and result.status == ExecutionStepStatus.SUCCEEDED
                    for result in dependency_results
                )

                if not dependencies_succeeded:
                    continue

                # Execute the individual step.
                try:
                    result = self._execute_step(
                        step=step,
                        task_spec=task_spec,
                        planning_result=planning_result,
                        repository_context=state.repository_context,
                        state=state,
                    )

                except Exception as exc:
                    result = ExecutionStepResult(
                        step_id=step.step_id,
                        status=ExecutionStepStatus.FAILED,
                        error_message=f"Step execution failed: {exc}",
                    )

                step_results[step.step_id] = result

                pending_steps.remove(step)
                progress_made = True

            # Handle steps that cannot make further progress.
            if not progress_made:
                for step in pending_steps:
                    step_results[step.step_id] = ExecutionStepResult(
                        step_id=step.step_id,
                        status=ExecutionStepStatus.BLOCKED,
                        error_message=(
                            "Step could not execute because its dependencies were not resolved."
                        ),
                    )

                pending_steps.clear()
                break

        # Evaluate the solution only after successful execution and testing.
        evaluation_error: str | None = None

        if (
            state.runtime_report is not None
            and state.runtime_report.status == RunStatus.SUCCEEDED
            and state.test_report is not None
            and state.test_report.passed
        ):
            try:
                state.evaluation_report = self._evaluate_solution(
                    task_spec=task_spec,
                    runtime_report=state.runtime_report,
                    test_report=state.test_report,
                )

            except Exception as exc:
                evaluation_error = f"Solution evaluation failed: {exc}"

        # Determine whether every planned step succeeded.
        all_steps_succeeded = all(
            result.status == ExecutionStepStatus.SUCCEEDED for result in step_results.values()
        )

        # Determine whether evaluation succeeded.
        evaluation_passed = evaluation_error is None and (
            state.evaluation_report is None or state.evaluation_report.passed
        )

        overall_status = (
            RunStatus.SUCCEEDED if all_steps_succeeded and evaluation_passed else RunStatus.FAILED
        )

        # Preserve the original execution plan order in the report.
        ordered_results = tuple(step_results[step.step_id] for step in execution_plan.steps)

        # Collect errors from individual steps.
        error_messages = [
            result.error_message for result in ordered_results if result.error_message is not None
        ]

        # Include evaluation errors and failed criteria.
        if evaluation_error is not None:
            error_messages.append(evaluation_error)

        if state.evaluation_report is not None:
            error_messages.extend(state.evaluation_report.failed_criteria)

        # Construct and return the final execution report.
        return ExecutionReport(
            plan_summary=execution_plan.plan_summary,
            status=overall_status,
            step_results=ordered_results,
            error_message=("; ".join(error_messages) if error_messages else None),
        )

    def _generate_solution(
        self,
        task_spec: TaskSpec,
        repository_context: RepositoryContext,
    ) -> str:
        """Generate solution code using the task and repository context."""

        return self.code_generator.generate(
            task_spec,
            repository_context,
        )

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
                task_spec=task_spec,
                repository_context=state.repository_context,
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
                    "Repository inspection completed. "
                    f"{len(state.repository_context.file_contents)} "
                    "files available in context."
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
