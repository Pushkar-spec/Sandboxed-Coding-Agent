from codeagent.application.execution.execution_planner import ExecutionPlanner
from codeagent.application.execution.plan_validator import PlanValidator
from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.domain.model import (
    PlanningResult,
    RetryFeedback,
    SandboxConfig,
    TaskSpec,
)
from codeagent.domain.profiles import sandbox_config_for_task


class PlanningPipeline:
    """Coordinates planning and deterministic policy validation."""

    def __init__(
        self,
        execution_planner: ExecutionPlanner,
        plan_validator: PlanValidator,
        resource_policy: ResourcePolicy,
    ) -> None:
        self.execution_planner = execution_planner
        self.plan_validator = plan_validator
        self.resource_policy = resource_policy

    def prepare(
        self,
        task_spec: TaskSpec,
        repository_context: RepositoryContext,
        sandbox_config: SandboxConfig | None = None,
        retry_feedback: tuple[RetryFeedback, ...] = (),
    ) -> PlanningResult:
        plan = self.execution_planner.plan(
            task_spec=task_spec,
            repository_context=repository_context,
            retry_feedback=retry_feedback,
        )

        validated_plan = self.plan_validator.validate(
            plan=plan,
            task_spec=task_spec,
            repository_context=repository_context,
        )

        candidate_config = (
            sandbox_config if sandbox_config is not None else sandbox_config_for_task(task_spec)
        )
        approved_config = self.resource_policy.validate(candidate_config)

        return PlanningResult(
            plan=validated_plan,
            sandbox_config=approved_config,
        )
