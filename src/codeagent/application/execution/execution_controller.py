import logging
from dataclasses import dataclass
from pathlib import Path

from codeagent.application.code_generator import CodeGenerationError, CodeGenerator
from codeagent.application.execution.resource_policy import ResourcePolicy, ResourcePolicyError
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.application.execution.workspace_manager import (
    ExecutionWorkspaceManager,
    WorkspaceSecurityError,
)
from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)
from codeagent.application.repository_discovery.models import (
    FileReadFailure,
    RepositoryContext,
)
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.application.testing.test_execution_pipeline import (
    TestExecutionPipeline,
)
from codeagent.application.testing.test_generator import TestGenerationError
from codeagent.application.testing.test_harness_validator import TestHarnessValidationError
from codeagent.domain.model import (
    EvaluationReport,
    EvaluationStatus,
    ExecutionReport,
    ExecutionStep,
    ExecutionStepResult,
    ExecutionStepStatus,
    ExecutionStepType,
    FailureKind,
    PlanningResult,
    RunStatus,
    RuntimeReport,
    SandboxResult,
    TaskSpec,
    TestSuiteReport,
)
from codeagent.domain.ports import Sandbox
from codeagent.evaluation.evaluator import Evaluator
from codeagent.evaluation.test_report_parser import TestReportParser
from codeagent.llm.errors import LLMProviderError

logger = logging.getLogger(__name__)

OPERATIONAL_STEP_EXCEPTIONS = (
    LLMProviderError,
    CodeGenerationError,
    TestGenerationError,
    ResourcePolicyError,
    WorkspaceSecurityError,
    TestHarnessValidationError,
    ValueError,
    OSError,
    TimeoutError,
    RuntimeError,
)

OPERATIONAL_EVALUATION_EXCEPTIONS = (
    ValueError,
    OSError,
    TimeoutError,
    RuntimeError,
)


@dataclass
class _ExecutionState:
    """Maintain information throughout an execution."""

    repository_context: RepositoryContext
    solution_code: str | None = None
    solution_target_files: tuple[str, ...] = ()
    generated_tests: str | None = None
    runtime_report: RuntimeReport | None = None
    test_report: TestSuiteReport | None = None
    evaluation_report: EvaluationReport | None = None
    cumulative_execution_s: float = 0.0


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
        resource_policy: ResourcePolicy | None = None,
        workspace_manager: ExecutionWorkspaceManager | None = None,
    ) -> None:
        self.code_generator = code_generator
        self.sandbox = sandbox
        self.runtime_monitor = runtime_monitor
        self.test_execution_pipeline = test_execution_pipeline
        self.test_report_parser = test_report_parser
        self.evaluator = evaluator
        self.content_reader = content_reader
        self.sensitive_file_filter = sensitive_file_filter
        self.resource_policy = resource_policy if resource_policy is not None else ResourcePolicy()
        self.workspace_manager = (
            workspace_manager
            if workspace_manager is not None
            else ExecutionWorkspaceManager(sensitive_file_filter=sensitive_file_filter)
        )

    def execute(
        self,
        task_spec: TaskSpec,
        planning_result: PlanningResult,
        repository_context: RepositoryContext,
        *,
        require_evaluation: bool = True,
        elapsed_execution_s: float = 0.0,
    ) -> ExecutionReport:
        """Execute a validated plan and return a structured report."""

        state = _ExecutionState(
            repository_context=repository_context,
            cumulative_execution_s=elapsed_execution_s,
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
                        step_type=step.step_type,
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

                # Catch known operational exceptions so step failures are recorded structurally,
                # while unexpected programming errors (e.g. AttributeError, TypeError) propagate.
                try:
                    result = self._execute_step(
                        step=step,
                        task_spec=task_spec,
                        planning_result=planning_result,
                        repository_context=state.repository_context,
                        state=state,
                    )
                except OPERATIONAL_STEP_EXCEPTIONS as exc:
                    failure_kind = self._classify_step_failure(step=step, exc=exc)
                    logger.warning(
                        "Step '%s' failed with %s (%s): %s",
                        step.step_id,
                        failure_kind.value,
                        type(exc).__name__,
                        exc,
                    )
                    result = ExecutionStepResult(
                        step_id=step.step_id,
                        step_type=step.step_type,
                        status=ExecutionStepStatus.FAILED,
                        error_message=f"Step execution failed: {exc}",
                        failure_kind=failure_kind,
                    )

                step_results[step.step_id] = result

                pending_steps.remove(step)
                progress_made = True

            # Handle steps that cannot make further progress.
            if not progress_made:
                for step in pending_steps:
                    step_results[step.step_id] = ExecutionStepResult(
                        step_id=step.step_id,
                        step_type=step.step_type,
                        status=ExecutionStepStatus.BLOCKED,
                        error_message=(
                            "Step could not execute because its dependencies were not resolved."
                        ),
                    )

                pending_steps.clear()
                break

        # Determine whether every planned step succeeded (an empty plan must never succeed).
        all_steps_succeeded = bool(step_results) and all(
            result.status == ExecutionStepStatus.SUCCEEDED for result in step_results.values()
        )

        # Evaluate the solution unless evaluation is explicitly not required.
        evaluation_error: str | None = None
        evaluation_status = (
            EvaluationStatus.NOT_REQUIRED
            if not require_evaluation
            else EvaluationStatus.NOT_PERFORMED
        )

        missing_prerequisites = self._missing_evaluation_prerequisites(
            step_results=step_results,
            state=state,
        )

        if require_evaluation and all_steps_succeeded and not missing_prerequisites:
            assert state.runtime_report is not None
            assert state.test_report is not None
            try:
                evaluation_report = self._evaluate_solution(
                    task_spec=task_spec,
                    runtime_report=state.runtime_report,
                    test_report=state.test_report,
                    solution_target_files=state.solution_target_files,
                )
            except OPERATIONAL_EVALUATION_EXCEPTIONS as exc:
                logger.warning(
                    "Solution evaluation failed (%s): %s",
                    type(exc).__name__,
                    exc,
                )
                evaluation_error = f"Solution evaluation failed: {exc}"
                evaluation_status = EvaluationStatus.ERROR
            else:
                if isinstance(evaluation_report, EvaluationReport):
                    state.evaluation_report = evaluation_report
                    evaluation_status = (
                        EvaluationStatus.PASSED
                        if evaluation_report.passed
                        else EvaluationStatus.FAILED
                    )
                else:
                    evaluation_status = EvaluationStatus.NOT_PERFORMED
                    evaluation_error = "Evaluation did not produce an evaluation report."
        elif require_evaluation and all_steps_succeeded and missing_prerequisites:
            evaluation_error = (
                "Required evaluation was not performed because mandatory stages/reports did not "
                f"complete: {', '.join(missing_prerequisites)}."
            )
        elif not step_results:
            evaluation_error = "Execution plan produced no step results."

        evaluation_satisfied = evaluation_status == EvaluationStatus.NOT_REQUIRED or (
            evaluation_status == EvaluationStatus.PASSED
            and state.evaluation_report is not None
            and state.evaluation_report.passed
        )

        overall_status = (
            RunStatus.SUCCEEDED
            if all_steps_succeeded and evaluation_satisfied
            else RunStatus.FAILED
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

        # Determine the overall failure category.
        overall_failure_kind: FailureKind | None = next(
            (
                result.failure_kind
                for result in ordered_results
                if result.status == ExecutionStepStatus.FAILED and result.failure_kind is not None
            ),
            None,
        )

        # If execution steps succeeded but required evaluation failed or did not run,
        # classify the overall failure as an evaluation failure.
        if (
            overall_status == RunStatus.FAILED
            and overall_failure_kind is None
            and (
                evaluation_status
                in (
                    EvaluationStatus.FAILED,
                    EvaluationStatus.ERROR,
                )
                or (
                    evaluation_status == EvaluationStatus.NOT_PERFORMED
                    and require_evaluation
                    and all_steps_succeeded
                )
            )
        ):
            overall_failure_kind = FailureKind.EVALUATION_FAILED

        # Get the sandbox result, if solution execution occurred.
        sandbox_result = (
            state.runtime_report.sandbox_result if state.runtime_report is not None else None
        )

        execution_duration_s = max(0.0, state.cumulative_execution_s - elapsed_execution_s)

        # Construct the complete execution report.
        return ExecutionReport(
            plan_summary=execution_plan.plan_summary,
            status=overall_status,
            step_results=ordered_results,
            evaluation_status=evaluation_status,
            evaluation_report=state.evaluation_report,
            error_message=("; ".join(error_messages) if error_messages else None),
            generated_code=state.solution_code,
            generated_tests=state.generated_tests,
            solution_target_files=state.solution_target_files,
            sandbox_result=sandbox_result,
            test_report=state.test_report,
            failure_kind=overall_failure_kind,
            execution_duration_s=execution_duration_s,
        )

    @staticmethod
    def _missing_evaluation_prerequisites(
        *,
        step_results: dict[str, ExecutionStepResult],
        state: _ExecutionState,
    ) -> list[str]:
        """Return missing mandatory stages or reports required before evaluation."""

        missing: list[str] = []
        succeeded_types = {
            result.step_type
            for result in step_results.values()
            if result.status == ExecutionStepStatus.SUCCEEDED and result.step_type is not None
        }

        for required_type in (
            ExecutionStepType.GENERATE,
            ExecutionStepType.EXECUTE,
            ExecutionStepType.TEST,
        ):
            if required_type not in succeeded_types:
                missing.append(f"missing {required_type.value.upper()} step")

        if not state.solution_code or not state.solution_code.strip():
            missing.append("missing generated code")

        if state.runtime_report is None:
            missing.append("missing runtime report")
        elif state.runtime_report.status != RunStatus.SUCCEEDED:
            missing.append("runtime execution did not succeed")

        if state.test_report is None:
            missing.append("missing test report")
        elif not state.test_report.passed or state.test_report.total_tests <= 0:
            missing.append("functional tests did not pass")

        return missing

    @staticmethod
    def _classify_step_failure(step: ExecutionStep, exc: Exception) -> FailureKind:
        """Map known operational exceptions to domain failure categories."""

        if isinstance(exc, (LLMProviderError, CodeGenerationError, TestGenerationError)):
            return FailureKind.GENERATION_ERROR

        if isinstance(exc, TimeoutError):
            return FailureKind.TIMEOUT

        if step.step_type == ExecutionStepType.GENERATE:
            return FailureKind.GENERATION_ERROR

        if isinstance(exc, (ResourcePolicyError, WorkspaceSecurityError, OSError)):
            return FailureKind.SANDBOX_ERROR

        if step.step_type == ExecutionStepType.TEST and isinstance(
            exc, (TestHarnessValidationError, ValueError)
        ):
            return FailureKind.EVALUATION_FAILED

        return FailureKind.SANDBOX_ERROR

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

    def _select_approved_workspace_files(
        self,
        repository_context: RepositoryContext,
    ) -> tuple[Path, ...]:
        """Select non-sensitive approved files to stage into the isolated workspace."""

        has_explicit_permissions = bool(
            repository_context.discovered_files
            or repository_context.readable_files
            or repository_context.modifiable_files
            or repository_context.file_contents
            or repository_context.read_failures
        )

        if has_explicit_permissions:
            candidates = (
                repository_context.modifiable_files
                or repository_context.readable_files
                or tuple(file.path for file in repository_context.file_contents)
            )
        else:
            candidates = repository_context.relevant_files

        approved: list[Path] = []
        seen: set[str] = set()

        for candidate in candidates:
            try:
                normalized = normalize_safe_relative_path(candidate)
            except ValueError:
                continue

            rel_path = Path(normalized)
            if self.sensitive_file_filter.is_sensitive(rel_path):
                continue

            if not (repository_context.root / rel_path).is_file():
                continue

            if normalized not in seen:
                seen.add(normalized)
                approved.append(rel_path)

        return tuple(approved)

    def _execute_solution(
        self,
        solution_code: str,
        planning_result: PlanningResult,
        repository_context: RepositoryContext,
        state: _ExecutionState,
    ) -> RuntimeReport:
        """Execute generated solution code inside an isolated sandbox workspace."""

        validated_config = self.resource_policy.validate(planning_result.sandbox_config)
        self.resource_policy.validate_cumulative_time(
            state.cumulative_execution_s,
            next_timeout_s=validated_config.timeout_s,
        )

        approved_files = self._select_approved_workspace_files(repository_context)

        with self.workspace_manager.isolated_workspace(
            source_root=repository_context.root,
            approved_files=approved_files,
            sensitive_file_filter=self.sensitive_file_filter,
        ) as workspace:
            sandbox_result = self.sandbox.run(
                code=solution_code,
                workdir=workspace.path,
                config=validated_config,
            )
            state.cumulative_execution_s += sandbox_result.duration_s

            validated_artifacts = self.workspace_manager.validate_artifacts(
                workspace=workspace,
                sandbox_result=sandbox_result,
                sensitive_file_filter=self.sensitive_file_filter,
                exclude_paths=workspace.seeded_files,
            )
            sandbox_result = SandboxResult(
                stdout=sandbox_result.stdout,
                stderr=sandbox_result.stderr,
                exit_code=sandbox_result.exit_code,
                duration_s=sandbox_result.duration_s,
                timed_out=sandbox_result.timed_out,
                artifacts=validated_artifacts,
                oom_killed=sandbox_result.oom_killed,
            )

        return self.runtime_monitor.monitor(sandbox_result)

    def _execute_tests(
        self,
        task_spec: TaskSpec,
        solution_code: str,
        planning_result: PlanningResult,
        state: _ExecutionState,
    ) -> TestSuiteReport:
        """Generate, validate and execute tests for the solution."""

        validated_config = self.resource_policy.validate(planning_result.sandbox_config)
        self.resource_policy.validate_cumulative_time(
            state.cumulative_execution_s,
            next_timeout_s=validated_config.timeout_s,
        )

        test_execution = None
        try:
            test_execution = self.test_execution_pipeline.run(
                task_spec=task_spec,
                solution_code=solution_code,
                config=validated_config,
            )
        finally:
            captured_tests = getattr(test_execution, "generated_tests", None)
            if not isinstance(captured_tests, str):
                pipeline_tests = getattr(
                    self.test_execution_pipeline,
                    "last_generated_tests",
                    None,
                )
                if isinstance(pipeline_tests, str):
                    captured_tests = pipeline_tests
            if isinstance(captured_tests, str):
                state.generated_tests = captured_tests

        duration_s = getattr(
            getattr(test_execution, "sandbox_result", test_execution),
            "duration_s",
            0.0,
        )
        state.cumulative_execution_s += duration_s

        return self.test_report_parser.parse(test_execution)

    def _evaluate_solution(
        self,
        task_spec: TaskSpec,
        runtime_report: RuntimeReport,
        test_report: TestSuiteReport,
        solution_target_files: tuple[str, ...],
    ) -> EvaluationReport:
        """Evaluate execution, artifacts and functional test results."""

        return self.evaluator.evaluate(
            spec=task_spec,
            result=runtime_report.sandbox_result,
            test_report=test_report,
            proposed_files=solution_target_files,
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
            # M1 supports one repository target per generation step.
            if len(step.target_files) != 1:
                raise ValueError(
                    "GENERATE step must target exactly one repository file."
                )

            # Normalize the target before preserving it in the execution state.
            target_file = normalize_safe_relative_path(step.target_files[0])

            generated_code = self._generate_solution(
                task_spec=task_spec,
                repository_context=state.repository_context,
            )

            if not isinstance(generated_code, str) or not generated_code.strip():
                raise CodeGenerationError("Generated code cannot be empty.")

            state.solution_code = generated_code
            state.solution_target_files = (target_file,)

            return ExecutionStepResult(
                step_id=step.step_id,
                step_type=step.step_type,
                status=ExecutionStepStatus.SUCCEEDED,
                output=f"Solution code generated successfully for '{target_file}'.",
            )

            return ExecutionStepResult(
                step_id=step.step_id,
                step_type=step.step_type,
                status=ExecutionStepStatus.SUCCEEDED,
                output="Solution code generated successfully.",
            )

        if step.step_type == ExecutionStepType.EXECUTE:
            if not state.solution_code or not state.solution_code.strip():
                raise ValueError("Cannot execute because solution code has not been generated.")

            runtime_report = self._execute_solution(
                solution_code=state.solution_code,
                planning_result=planning_result,
                repository_context=state.repository_context,
                state=state,
            )

            if not isinstance(runtime_report, RuntimeReport):
                raise RuntimeError("Runtime monitor did not produce a valid RuntimeReport.")

            state.runtime_report = runtime_report

            return ExecutionStepResult(
                step_id=step.step_id,
                step_type=step.step_type,
                status=(
                    ExecutionStepStatus.SUCCEEDED
                    if runtime_report.status == RunStatus.SUCCEEDED
                    else ExecutionStepStatus.FAILED
                ),
                output=runtime_report.sandbox_result.stdout,
                error_message=runtime_report.failure_message,
                failure_kind=runtime_report.failure_kind,
                runtime_report=runtime_report,
            )

        if step.step_type == ExecutionStepType.TEST:
            if not state.solution_code or not state.solution_code.strip():
                raise ValueError("Cannot run tests because solution code has not been generated.")

            if not isinstance(state.runtime_report, RuntimeReport):
                raise ValueError("Cannot run tests because execution has not completed.")

            if state.runtime_report.status != RunStatus.SUCCEEDED:
                raise ValueError("Cannot run tests because solution execution failed.")

            test_report = self._execute_tests(
                task_spec=task_spec,
                solution_code=state.solution_code,
                planning_result=planning_result,
                state=state,
            )

            if not isinstance(test_report, TestSuiteReport):
                raise RuntimeError("Test report parser did not produce a valid TestSuiteReport.")

            state.test_report = test_report

            if test_report.total_tests <= 0:
                return ExecutionStepResult(
                    step_id=step.step_id,
                    step_type=step.step_type,
                    status=ExecutionStepStatus.FAILED,
                    output="0/0 tests passed.",
                    error_message="Test execution ran zero tests.",
                    failure_kind=FailureKind.EVALUATION_FAILED,
                )

            return ExecutionStepResult(
                step_id=step.step_id,
                step_type=step.step_type,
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
                failure_kind=None if test_report.passed else FailureKind.EVALUATION_FAILED,
            )

        if step.step_type == ExecutionStepType.INSPECT:
            state.repository_context = self._inspect_repository(
                step=step,
                repository_context=state.repository_context,
            )

            return ExecutionStepResult(
                step_id=step.step_id,
                step_type=step.step_type,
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
        extra_failures: list[FileReadFailure] = []

        allowed_readable = {
            normalize_safe_relative_path(path)
            for path in (
                repository_context.readable_files
                or repository_context.modifiable_files
                or repository_context.relevant_files
            )
            if not self.sensitive_file_filter.is_sensitive(path)
        }

        for target in step.target_files:
            try:
                normalized = normalize_safe_relative_path(target)
            except ValueError as exc:
                extra_failures.append(
                    FileReadFailure(path=Path(target), reason=str(exc)),
                )
                continue

            relative_path = Path(normalized)

            if self.sensitive_file_filter.is_sensitive(relative_path):
                extra_failures.append(
                    FileReadFailure(
                        path=relative_path,
                        reason="File excluded because it is sensitive",
                    ),
                )
                continue

            if allowed_readable and normalized not in allowed_readable:
                extra_failures.append(
                    FileReadFailure(
                        path=relative_path,
                        reason="File is not authorized for inspection",
                    ),
                )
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
                "read_failures": (
                    repository_context.read_failures + tuple(extra_failures) + read_result.failures
                ),
            }
        )
