from collections.abc import Callable
from pathlib import Path

from codeagent.application.execution.execution_controller import (
    ExecutionController,
)
from codeagent.application.execution.execution_planner import ExecutionPlanningError
from codeagent.application.execution.plan_validator import (
    PlanSecurityError,
    PlanValidationError,
)
from codeagent.application.execution.planning_pipeline import (
    PlanningPipeline,
)
from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.execution.retry_feedback_builder import (
    RetryFeedbackBuilder,
)
from codeagent.application.path_safety import normalize_safe_relative_path
from codeagent.application.repository_discovery.discovery import (
    RepositoryDiscovery,
)
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.application.repository_file_applier import (
    FileApplicationError,
    FileSnapshot,
    RepositoryFileApplier,
)
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.domain.model import (
    AttemptRecord,
    ExecutionPlan,
    ExecutionStepType,
    FailureKind,
    RetryFeedback,
    RunResult,
    RunStatus,
)
from codeagent.domain.profiles import PROFILES
from codeagent.llm.errors import LLMConfigurationError, LLMRequestError


class CodingAgent:
    """Coordinates task analysis, planning, execution, and result reporting."""

    def __init__(
        self,
        task_analyzer: TaskAnalyzer,
        repository_discovery: RepositoryDiscovery,
        planning_pipeline: PlanningPipeline,
        execution_controller: ExecutionController,
        retry_feedback_builder: RetryFeedbackBuilder,
        resource_policy: ResourcePolicy,
        file_applier: RepositoryFileApplier,
    ) -> None:
        self.task_analyzer = task_analyzer
        self.repository_discovery = repository_discovery
        self.planning_pipeline = planning_pipeline
        self.execution_controller = execution_controller
        self.retry_feedback_builder = retry_feedback_builder
        self.resource_policy = resource_policy
        self.file_applier = file_applier

    def run(
        self,
        task: str,
        repository_root: Path,
        *,
        on_attempt_complete: Callable[[AttemptRecord], None] | None = None,
    ) -> RunResult:
        """Execute a coding task with bounded retries and safe file application."""

        # 1. Understand the user's task.
        task_spec = self.task_analyzer.analyze(task)

        # 2. Discover relevant repository files.
        repository_context = self.repository_discovery.discover(
            root=repository_root,
            task=task_spec.task,
        )

        # 3. Calculate the effective attempt limit.
        profile_max_attempts = PROFILES[task_spec.complexity].max_attempts

        max_attempts = min(
            profile_max_attempts,
            self.resource_policy.max_attempts,
        )

        attempts: list[AttemptRecord] = []
        retry_feedback: list[RetryFeedback] = []
        snapshots_by_target: dict[str, FileSnapshot] = {}
        cumulative_execution_s = 0.0

        # 4. Retry loop.
        for attempt_number in range(1, max_attempts + 1):
            self.resource_policy.validate_attempt(attempt_number)

            # 5. Generate and validate the execution plan.
            try:
                planning_result = self.planning_pipeline.prepare(
                    task_spec=task_spec,
                    repository_context=repository_context,
                    retry_feedback=tuple(retry_feedback),
                )
            except PlanSecurityError:
                raise
            except (ExecutionPlanningError, PlanValidationError) as exc:
                attempt = AttemptRecord(
                    attempt_number=attempt_number,
                    failure_kind=FailureKind.GENERATION_ERROR,
                    failure_message=str(exc),
                )
                attempts.append(attempt)
                if on_attempt_complete is not None:
                    on_attempt_complete(attempt)

                if attempt_number >= max_attempts:
                    break

                retry_feedback.append(
                    RetryFeedback(
                        attempt_number=attempt_number,
                        failure_kind=FailureKind.GENERATION_ERROR,
                        failure_message=str(exc)[:1000],
                    )
                )
                continue

            # 5b. Extract the single validated target and capture baseline once.
            try:
                target_file = self._extract_single_target(planning_result.plan)
                snapshot = snapshots_by_target.get(target_file)
                if snapshot is None:
                    snapshot = self.file_applier.capture_snapshot(
                        repository_root=repository_root,
                        target_file=target_file,
                        repository_context=repository_context,
                        plan=planning_result.plan,
                    )
                    snapshots_by_target[target_file] = snapshot
            except FileApplicationError as exc:
                attempt = AttemptRecord(
                    attempt_number=attempt_number,
                    failure_kind=FailureKind.SANDBOX_ERROR,
                    failure_message=str(exc),
                )
                attempts.append(attempt)
                if on_attempt_complete is not None:
                    on_attempt_complete(attempt)
                return RunResult(
                    task_spec=task_spec,
                    status=RunStatus.FAILED,
                    attempts=tuple(attempts),
                    final_code=None,
                    error_message=str(exc),
                )

            # 6. Check whether the execution budget is exhausted.
            self.resource_policy.validate_cumulative_time(
                elapsed_s=cumulative_execution_s,
                next_timeout_s=planning_result.sandbox_config.timeout_s,
            )

            # 7. Execute the plan.
            try:
                execution_report = self.execution_controller.execute(
                    task_spec=task_spec,
                    planning_result=planning_result,
                    repository_context=repository_context,
                    elapsed_execution_s=cumulative_execution_s,
                )
            except (LLMConfigurationError, LLMRequestError):
                raise

            # 8. Update cumulative execution time.
            cumulative_execution_s += execution_report.execution_duration_s

            # 9. When execution and evaluation succeed, verify and apply before completion.
            if execution_report.status == RunStatus.SUCCEEDED:
                application_error = self._apply_validated_solution(
                    repository_root=repository_root,
                    snapshot=snapshot,
                    generated_code=execution_report.generated_code,
                    solution_target_files=execution_report.solution_target_files,
                    repository_context=repository_context,
                    plan=planning_result.plan,
                )
                effective_targets = execution_report.solution_target_files or (
                    snapshot.target_path,
                )
                if application_error is None:
                    attempt = AttemptRecord(
                        attempt_number=attempt_number,
                        generated_code=execution_report.generated_code,
                        generated_tests=execution_report.generated_tests,
                        solution_target_files=effective_targets,
                        sandbox_result=execution_report.sandbox_result,
                        evaluation=execution_report.evaluation_report,
                        evaluation_status=execution_report.evaluation_status,
                        test_report=execution_report.test_report,
                        step_results=execution_report.step_results,
                        failure_kind=None,
                        failure_message=None,
                    )
                    attempts.append(attempt)
                    if on_attempt_complete is not None:
                        on_attempt_complete(attempt)
                    return RunResult(
                        task_spec=task_spec,
                        status=RunStatus.SUCCEEDED,
                        attempts=tuple(attempts),
                        final_code=execution_report.generated_code,
                        error_message=None,
                    )

                attempt = AttemptRecord(
                    attempt_number=attempt_number,
                    generated_code=execution_report.generated_code,
                    generated_tests=execution_report.generated_tests,
                    solution_target_files=effective_targets,
                    sandbox_result=execution_report.sandbox_result,
                    evaluation=execution_report.evaluation_report,
                    evaluation_status=execution_report.evaluation_status,
                    test_report=execution_report.test_report,
                    step_results=execution_report.step_results,
                    failure_kind=FailureKind.SANDBOX_ERROR,
                    failure_message=application_error,
                )
                attempts.append(attempt)
                if on_attempt_complete is not None:
                    on_attempt_complete(attempt)
                return RunResult(
                    task_spec=task_spec,
                    status=RunStatus.FAILED,
                    attempts=tuple(attempts),
                    final_code=execution_report.generated_code,
                    error_message=application_error,
                )

            # 10. Record failed attempt diagnostics without modifying the repository.
            attempt = AttemptRecord(
                attempt_number=attempt_number,
                generated_code=execution_report.generated_code,
                generated_tests=execution_report.generated_tests,
                solution_target_files=execution_report.solution_target_files,
                sandbox_result=execution_report.sandbox_result,
                evaluation=execution_report.evaluation_report,
                evaluation_status=execution_report.evaluation_status,
                test_report=execution_report.test_report,
                step_results=execution_report.step_results,
                failure_kind=execution_report.failure_kind,
                failure_message=execution_report.error_message,
            )
            attempts.append(attempt)
            if on_attempt_complete is not None:
                on_attempt_complete(attempt)

            # 11. Stop if no attempts remain.
            if attempt_number >= max_attempts:
                break

            # 12. Build feedback for the next attempt.
            feedback = self.retry_feedback_builder.build(
                report=execution_report,
                attempt_number=attempt_number,
            )
            retry_feedback.append(feedback)

        # 13. Return the final failure result.
        last_attempt = attempts[-1]

        return RunResult(
            task_spec=task_spec,
            status=RunStatus.FAILED,
            attempts=tuple(attempts),
            final_code=last_attempt.generated_code,
            error_message=(
                last_attempt.failure_message or "Execution failed after all permitted attempts."
            ),
        )

    @staticmethod
    def _extract_single_target(plan: ExecutionPlan) -> str:
        """Extract and validate the single GENERATE target file from a plan."""

        generate_steps = [
            step for step in plan.steps if step.step_type == ExecutionStepType.GENERATE
        ]
        if len(generate_steps) != 1 or len(generate_steps[0].target_files) != 1:
            raise FileApplicationError(
                "Execution plan must specify exactly one GENERATE step with one target file."
            )
        try:
            return normalize_safe_relative_path(generate_steps[0].target_files[0])
        except ValueError as exc:
            raise FileApplicationError(str(exc)) from exc

    def _apply_validated_solution(
        self,
        *,
        repository_root: Path,
        snapshot: FileSnapshot,
        generated_code: str | None,
        solution_target_files: tuple[str, ...],
        repository_context: RepositoryContext,
        plan: ExecutionPlan,
    ) -> str | None:
        """Validate application preconditions and apply code via RepositoryFileApplier."""

        if not isinstance(generated_code, str) or not generated_code.strip():
            return "Cannot apply changes because generated code is missing or empty."

        if len(solution_target_files) > 1:
            return (
                "Refusing to apply changes because more than one target file was produced: "
                f"{', '.join(solution_target_files)}."
            )

        if len(solution_target_files) == 1:
            try:
                normalized_report_target = normalize_safe_relative_path(solution_target_files[0])
            except ValueError as exc:
                return f"Unsafe target file path reported for application: {exc}"
            if normalized_report_target != snapshot.target_path:
                return (
                    f"Target file mismatch between snapshot '{snapshot.target_path}' and "
                    f"execution report '{normalized_report_target}'."
                )

        try:
            self.file_applier.apply(
                repository_root=repository_root,
                snapshot=snapshot,
                generated_code=generated_code,
                repository_context=repository_context,
                plan=plan,
            )
        except FileApplicationError as exc:
            return str(exc)

        return None
