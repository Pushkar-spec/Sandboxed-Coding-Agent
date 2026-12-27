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
from codeagent.application.repository_discovery.discovery import (
    RepositoryDiscovery,
)
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.domain.model import (
    AttemptRecord,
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
    ) -> None:
        self.task_analyzer = task_analyzer
        self.repository_discovery = repository_discovery
        self.planning_pipeline = planning_pipeline
        self.execution_controller = execution_controller
        self.retry_feedback_builder = retry_feedback_builder
        self.resource_policy = resource_policy

    def run(
        self,
        task: str,
        repository_root: Path,
        *,
        on_attempt_complete: Callable[[AttemptRecord], None] | None = None,
    ) -> RunResult:
        """Execute a coding task with bounded retries."""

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

            # 9. Record the attempt with full diagnostics.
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

            # 10. Return immediately if execution succeeds.
            if execution_report.status == RunStatus.SUCCEEDED:
                return RunResult(
                    task_spec=task_spec,
                    status=RunStatus.SUCCEEDED,
                    attempts=tuple(attempts),
                    final_code=execution_report.generated_code,
                    error_message=None,
                )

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
