from pathlib import Path
from unittest.mock import Mock, create_autospec

import pytest

from codeagent.application.coding_agent import CodingAgent
from codeagent.application.execution.execution_controller import ExecutionController
from codeagent.application.execution.planning_pipeline import PlanningPipeline
from codeagent.application.execution.resource_policy import ResourcePolicy, ResourcePolicyError
from codeagent.application.execution.retry_feedback_builder import RetryFeedbackBuilder
from codeagent.application.repository_discovery.discovery import RepositoryDiscovery
from codeagent.application.repository_discovery.models import (
    RepositoryContext,
)
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.domain.model import (
    Complexity,
    EvaluationReport,
    ExecutionPlan,
    ExecutionReport,
    ExecutionStep,
    ExecutionStepType,
    PlanningResult,
    RetryFeedback,
    RunStatus,
    SandboxConfig,
    TaskSpec,
)


@pytest.fixture
def task_spec() -> TaskSpec:
    return TaskSpec(
        task="Implement user authentication",
        complexity=Complexity.STANDARD,
        acceptance_criteria=("Users can log in",),
    )


@pytest.fixture
def repository_context() -> RepositoryContext:
    return RepositoryContext(
        root=Path("project"),
        task="Implement user authentication",
    )


@pytest.fixture
def planning_result() -> PlanningResult:
    plan = ExecutionPlan(
        plan_summary="Implement authentication",
        steps=(
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate authentication code",
            ),
        ),
    )

    return PlanningResult(
        plan=plan,
        sandbox_config=SandboxConfig(),
    )


@pytest.fixture
def coding_agent(
    task_spec: TaskSpec,
    repository_context: RepositoryContext,
) -> tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock]:

    task_analyzer = create_autospec(TaskAnalyzer, instance=True)
    repository_discovery = create_autospec(RepositoryDiscovery, instance=True)
    planning_pipeline = create_autospec(PlanningPipeline, instance=True)
    execution_controller = create_autospec(ExecutionController, instance=True)
    retry_feedback_builder = create_autospec(RetryFeedbackBuilder, instance=True)

    task_analyzer.analyze.return_value = task_spec
    repository_discovery.discover.return_value = repository_context

    agent = CodingAgent(
        task_analyzer=task_analyzer,
        repository_discovery=repository_discovery,
        planning_pipeline=planning_pipeline,
        execution_controller=execution_controller,
        retry_feedback_builder=retry_feedback_builder,
        resource_policy=ResourcePolicy(),
    )

    return (
        agent,
        task_analyzer,
        repository_discovery,
        planning_pipeline,
        execution_controller,
        retry_feedback_builder,
    )


def test_first_attempt_succeeds(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent

    planner.prepare.return_value = planning_result

    controller.execute.return_value = ExecutionReport(
        plan_summary="Authentication implementation",
        status=RunStatus.SUCCEEDED,
        generated_code="print('authentication implemented')",
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=2.0,
    )

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 1
    assert result.final_code == "print('authentication implemented')"

    planner.prepare.assert_called_once()
    controller.execute.assert_called_once()
    feedback_builder.build.assert_not_called()


def test_failed_attempt_then_success(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent

    planner.prepare.return_value = planning_result

    failed_report = ExecutionReport(
        plan_summary="Authentication implementation",
        status=RunStatus.FAILED,
        generated_code="print('incomplete')",
        error_message="Tests failed",
        execution_duration_s=2.0,
    )

    successful_report = ExecutionReport(
        plan_summary="Authentication implementation",
        status=RunStatus.SUCCEEDED,
        generated_code="print('authentication implemented')",
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=3.0,
    )

    feedback = RetryFeedback(
        attempt_number=1,
        failure_message="Tests failed",
    )

    controller.execute.side_effect = [failed_report, successful_report]
    feedback_builder.build.return_value = feedback

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 2
    assert result.attempts[0].failure_message == "Tests failed"
    assert result.final_code == "print('authentication implemented')"

    assert planner.prepare.call_count == 2
    assert controller.execute.call_count == 2
    feedback_builder.build.assert_called_once_with(
        report=failed_report,
        attempt_number=1,
    )

    second_planning_call = planner.prepare.call_args_list[1]
    assert second_planning_call.kwargs["retry_feedback"] == (feedback,)


def test_all_attempts_fail(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent

    planner.prepare.return_value = planning_result

    failed_reports = [
        ExecutionReport(
            plan_summary="Authentication implementation",
            status=RunStatus.FAILED,
            generated_code=f"code_attempt_{number}",
            error_message=f"Attempt {number} failed",
            execution_duration_s=1.0,
        )
        for number in range(1, 5)
    ]

    controller.execute.side_effect = failed_reports

    feedback_builder.build.side_effect = [
        RetryFeedback(attempt_number=number) for number in range(1, 4)
    ]

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == 4
    assert result.final_code == "code_attempt_4"
    assert result.error_message == "Attempt 4 failed"

    assert planner.prepare.call_count == 4
    assert controller.execute.call_count == 4
    assert feedback_builder.build.call_count == 3


def test_stops_when_cumulative_execution_budget_is_exhausted(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent

    # Total permitted execution time.
    agent.resource_policy.max_cumulative_execution_s = 9.0

    # Each attempt is allowed a maximum of 5 seconds.
    bounded_planning_result = planning_result.model_copy(
        update={
            "sandbox_config": planning_result.sandbox_config.model_copy(
                update={"timeout_s": 5}
            )
        }
    )

    planner.prepare.return_value = bounded_planning_result

    # First attempt consumes the entire 5 seconds.
    controller.execute.return_value = ExecutionReport(
        plan_summary="Authentication implementation",
        status=RunStatus.FAILED,
        generated_code="incomplete",
        error_message="Tests failed",
        execution_duration_s=5.0,
    )

    # The second attempt would exceed the remaining budget.
    with pytest.raises(ResourcePolicyError):
        agent.run("Implement user authentication", Path("project"))

    # First attempt executed; second was rejected before execution.
    assert controller.execute.call_count == 1

    # Planning happens again before the second budget check.
    assert planner.prepare.call_count == 2

    # Feedback from the first failure was generated.
    assert feedback_builder.build.call_count == 1


def test_global_attempt_limit_overrides_profile_limit(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent

    # STANDARD profile allows 4, but global policy allows only 2.
    agent.resource_policy.max_attempts = 2
    planner.prepare.return_value = planning_result

    controller.execute.return_value = ExecutionReport(
        plan_summary="Authentication implementation",
        status=RunStatus.FAILED,
        error_message="Tests failed",
        execution_duration_s=1.0,
    )

    feedback_builder.build.side_effect = [
        RetryFeedback(attempt_number=1),
    ]

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == 2
    assert controller.execute.call_count == 2
    assert planner.prepare.call_count == 2
    assert feedback_builder.build.call_count == 1


def test_profile_attempt_limit_overrides_global_limit(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, task_analyzer, _, planner, controller, feedback_builder = coding_agent

    # Change the task complexity to SIMPLE.
    # SIMPLE profile allows 3, while global policy allows 5.
    task_analyzer.analyze.return_value = TaskSpec(
        task="Implement user authentication",
        complexity=Complexity.SIMPLE,
    )
    agent.resource_policy.max_attempts = 5

    planner.prepare.return_value = planning_result

    controller.execute.return_value = ExecutionReport(
        plan_summary="Authentication implementation",
        status=RunStatus.FAILED,
        error_message="Tests failed",
        execution_duration_s=1.0,
    )

    feedback_builder.build.side_effect = [
        RetryFeedback(attempt_number=1),
        RetryFeedback(attempt_number=2),
    ]

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == 3
    assert controller.execute.call_count == 3
    assert planner.prepare.call_count == 3
    assert feedback_builder.build.call_count == 2



def test_retry_feedback_is_preserved_in_order(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent

    planner.prepare.return_value = planning_result

    failed_reports = [
        ExecutionReport(
            plan_summary="Authentication implementation",
            status=RunStatus.FAILED,
            error_message=f"Attempt {number} failed",
            execution_duration_s=1.0,
        )
        for number in range(1, 5)
    ]

    controller.execute.side_effect = failed_reports

    feedback_items = [
        RetryFeedback(
            attempt_number=1,
            failure_message="Missing login validation",
        ),
        RetryFeedback(
            attempt_number=2,
            failure_message="Incorrect password handling",
        ),
        RetryFeedback(
            attempt_number=3,
            failure_message="Session creation failed",
        ),
        RetryFeedback(
            attempt_number=4,
            failure_message="Docker sandbox creation failed"
        )
    ]

    feedback_builder.build.side_effect = feedback_items

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == 4

    assert planner.prepare.call_count == 4

    planning_calls = planner.prepare.call_args_list

    assert planning_calls[0].kwargs["retry_feedback"] == ()
    assert planning_calls[1].kwargs["retry_feedback"] == (
        feedback_items[0],
    )
    assert planning_calls[2].kwargs["retry_feedback"] == (
        feedback_items[0],
        feedback_items[1],
    )
    assert planning_calls[3].kwargs["retry_feedback"] == (
    feedback_items[0],
    feedback_items[1],
    feedback_items[2],
    )

    assert feedback_builder.build.call_count == 3
