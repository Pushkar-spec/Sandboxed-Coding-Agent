from pathlib import Path
from typing import cast
from unittest.mock import Mock, create_autospec

import pytest

from codeagent.application.coding_agent import CodingAgent
from codeagent.application.execution.execution_controller import ExecutionController
from codeagent.application.execution.execution_planner import ExecutionPlanningError
from codeagent.application.execution.plan_validator import PlanSecurityError, PlanValidationError
from codeagent.application.execution.planning_pipeline import PlanningPipeline
from codeagent.application.execution.resource_policy import ResourcePolicy, ResourcePolicyError
from codeagent.application.execution.retry_feedback_builder import RetryFeedbackBuilder
from codeagent.application.repository_discovery.discovery import RepositoryDiscovery
from codeagent.application.repository_discovery.models import (
    RepositoryContext,
)
from codeagent.application.repository_file_applier import (
    FileApplicationConflictError,
    FileApplicationSecurityError,
    FileSnapshot,
    RepositoryFileApplier,
)
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.domain.model import (
    AttemptRecord,
    Complexity,
    EvaluationReport,
    EvaluationStatus,
    ExecutionPlan,
    ExecutionReport,
    ExecutionStep,
    ExecutionStepResult,
    ExecutionStepStatus,
    ExecutionStepType,
    FailureKind,
    PlanningResult,
    RetryFeedback,
    RunStatus,
    SandboxConfig,
    TaskSpec,
    TestFailure,
    TestSuiteReport,
)
from codeagent.llm.errors import LLMConfigurationError, LLMRequestError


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
        discovered_files=(Path("src/auth.py"),),
        readable_files=(Path("src/auth.py"),),
        modifiable_files=(Path("src/auth.py"),),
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
                target_files=("src/auth.py",),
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
    file_applier = create_autospec(RepositoryFileApplier, instance=True)

    task_analyzer.analyze.return_value = task_spec
    repository_discovery.discover.return_value = repository_context
    file_applier.capture_snapshot.return_value = FileSnapshot(
        target_path="src/auth.py",
        original_bytes=b"def authenticate():\n    return False\n",
        original_sha256="baseline-sha256",
    )

    agent = CodingAgent(
        task_analyzer=task_analyzer,
        repository_discovery=repository_discovery,
        planning_pipeline=planning_pipeline,
        execution_controller=execution_controller,
        retry_feedback_builder=retry_feedback_builder,
        resource_policy=ResourcePolicy(),
        file_applier=file_applier,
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
            "sandbox_config": planning_result.sandbox_config.model_copy(update={"timeout_s": 5})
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
        RetryFeedback(attempt_number=4, failure_message="Docker sandbox creation failed"),
    ]

    feedback_builder.build.side_effect = feedback_items

    result = agent.run("Implement user authentication", Path("project"))

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == 4

    assert planner.prepare.call_count == 4

    planning_calls = planner.prepare.call_args_list

    assert planning_calls[0].kwargs["retry_feedback"] == ()
    assert planning_calls[1].kwargs["retry_feedback"] == (feedback_items[0],)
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


def test_attempt_record_preserves_step_and_test_diagnostics(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent
    planner.prepare.return_value = planning_result

    step_results = (
        ExecutionStepResult(
            step_id="generate",
            step_type=ExecutionStepType.GENERATE,
            status=ExecutionStepStatus.SUCCEEDED,
        ),
        ExecutionStepResult(
            step_id="execute",
            step_type=ExecutionStepType.EXECUTE,
            status=ExecutionStepStatus.FAILED,
            failure_kind=FailureKind.EXECUTION_ERROR,
            error_message="Exit code 1",
        ),
        ExecutionStepResult(
            step_id="test",
            step_type=ExecutionStepType.TEST,
            status=ExecutionStepStatus.BLOCKED,
            error_message="Blocked by prerequisite step 'execute'.",
        ),
    )
    test_report = TestSuiteReport(
        passed=False,
        total_tests=3,
        passed_tests=1,
        failed_tests=2,
        failures=(
            TestFailure(test="test_add_positive", message="assert -1 == 3"),
            TestFailure(test="test_add_negative", message="assert 1 == -3"),
        ),
    )
    failed_report = ExecutionReport(
        plan_summary="Calculator fix",
        status=RunStatus.FAILED,
        step_results=step_results,
        generated_code="def add(a, b): return a - b",
        test_report=test_report,
        evaluation_status=EvaluationStatus.NOT_PERFORMED,
        failure_kind=FailureKind.EXECUTION_ERROR,
        error_message="Runtime execution failed",
        execution_duration_s=1.0,
    )
    succeeded_report = ExecutionReport(
        plan_summary="Calculator fix",
        status=RunStatus.SUCCEEDED,
        step_results=(
            ExecutionStepResult(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                status=ExecutionStepStatus.SUCCEEDED,
            ),
        ),
        generated_code="def add(a, b): return a + b",
        test_report=TestSuiteReport(passed=True, total_tests=3, passed_tests=3, failed_tests=0),
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )
    controller.execute.side_effect = [failed_report, succeeded_report]
    feedback_builder.build.return_value = RetryFeedback(
        attempt_number=1,
        failure_kind=FailureKind.EXECUTION_ERROR,
        failure_message="Runtime execution failed",
    )

    result = agent.run("Fix calculator", Path("project"))

    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 2
    first_attempt = result.attempts[0]
    assert first_attempt.step_results == step_results
    assert first_attempt.evaluation_status == EvaluationStatus.NOT_PERFORMED
    assert first_attempt.test_report == test_report
    assert first_attempt.failure_kind == FailureKind.EXECUTION_ERROR
    assert result.attempts[1].evaluation_status == EvaluationStatus.PASSED


def test_structural_planning_error_is_recorded_and_retried(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, _ = coding_agent

    planner.prepare.side_effect = [
        PlanValidationError("Plan must include a test step."),
        ExecutionPlanningError("Planner returned invalid JSON"),
        planning_result,
    ]
    controller.execute.return_value = ExecutionReport(
        plan_summary="Calculator fix",
        status=RunStatus.SUCCEEDED,
        generated_code="def add(a, b): return a + b",
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )

    result = agent.run("Fix calculator", Path("project"))

    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 3
    assert result.attempts[0].failure_kind == FailureKind.GENERATION_ERROR
    assert result.attempts[1].failure_kind == FailureKind.GENERATION_ERROR
    assert planner.prepare.call_count == 3
    assert len(planner.prepare.call_args_list[1].kwargs["retry_feedback"]) == 1


@pytest.mark.parametrize(
    "fatal_error",
    [
        PlanSecurityError("Path traversal outside workspace"),
        LLMConfigurationError("Invalid Ollama model configuration"),
        LLMRequestError("LLM endpoint unreachable"),
    ],
)
def test_permanent_security_or_provider_errors_do_not_retry(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    fatal_error: Exception,
) -> None:
    agent, _, _, planner, controller, _ = coding_agent
    planner.prepare.side_effect = fatal_error

    with pytest.raises(type(fatal_error)):
        agent.run("Fix calculator", Path("project"))

    assert planner.prepare.call_count == 1
    controller.execute.assert_not_called()


def test_agent_preserves_generated_tests_and_notifies_per_attempt(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent
    planner.prepare.return_value = planning_result

    attempt_1_report = ExecutionReport(
        plan_summary="Attempt 1",
        status=RunStatus.FAILED,
        generated_code="def add(a, b):\n    return a - b",
        generated_tests="def test_add():\n    assert add(2, 3) == 5",
        solution_target_files=("calculator.py",),
        evaluation_status=EvaluationStatus.NOT_PERFORMED,
        failure_kind=FailureKind.EVALUATION_FAILED,
        error_message="test_add failed",
        execution_duration_s=1.0,
    )
    attempt_2_report = ExecutionReport(
        plan_summary="Attempt 2",
        status=RunStatus.SUCCEEDED,
        generated_code="def add(a, b):\n    return a + b",
        generated_tests="def test_add():\n    assert add(2, 3) == 5",
        solution_target_files=("src/auth.py",),
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )
    controller.execute.side_effect = [attempt_1_report, attempt_2_report]
    feedback_builder.build.return_value = RetryFeedback(
        attempt_number=1,
        failure_kind=FailureKind.EVALUATION_FAILED,
        failure_message="test_add failed",
    )

    observed_attempts: list[tuple[int, str | None, str | None]] = []

    def record_callback(attempt: AttemptRecord) -> None:
        observed_attempts.append(
            (
                attempt.attempt_number,
                attempt.generated_code,
                attempt.generated_tests,
            )
        )

    result = agent.run(
        "Fix calculator",
        Path("project"),
        on_attempt_complete=record_callback,
    )

    assert result.status == RunStatus.SUCCEEDED
    assert observed_attempts == [
        (1, "def add(a, b):\n    return a - b", "def test_add():\n    assert add(2, 3) == 5"),
        (2, "def add(a, b):\n    return a + b", "def test_add():\n    assert add(2, 3) == 5"),
    ]
    assert result.attempts[0].generated_tests == "def test_add():\n    assert add(2, 3) == 5"
    assert result.attempts[0].solution_target_files == ("calculator.py",)
    assert result.attempts[1].generated_tests == "def test_add():\n    assert add(2, 3) == 5"


def test_agent_captures_snapshot_before_execution_and_applies_on_success(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, _ = coding_agent
    planner.prepare.return_value = planning_result

    call_order: list[str] = []
    snapshot = FileSnapshot(
        target_path="src/auth.py",
        original_bytes=b"old",
        original_sha256="old-hash",
    )

    def capture_side_effect(*args: object, **kwargs: object) -> FileSnapshot:
        call_order.append("capture_snapshot")
        return snapshot

    def execute_side_effect(*args: object, **kwargs: object) -> ExecutionReport:
        call_order.append("execute")
        return ExecutionReport(
            plan_summary="Auth",
            status=RunStatus.SUCCEEDED,
            generated_code="def authenticate():\n    return True\n",
            generated_tests="def test_auth():\n    assert authenticate() is True\n",
            solution_target_files=("src/auth.py",),
            evaluation_status=EvaluationStatus.PASSED,
            evaluation_report=EvaluationReport(passed=True),
            execution_duration_s=1.0,
        )

    def apply_side_effect(*args: object, **kwargs: object) -> None:
        call_order.append("apply")

    applier_mock = cast(Mock, agent.file_applier)
    applier_mock.capture_snapshot.side_effect = capture_side_effect
    controller.execute.side_effect = execute_side_effect
    applier_mock.apply.side_effect = apply_side_effect

    result = agent.run("Fix auth", Path("project"))

    assert result.status == RunStatus.SUCCEEDED
    assert call_order == ["capture_snapshot", "execute", "apply"]


def test_agent_reuses_snapshot_across_retries_and_skips_apply_on_failures(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent
    planner.prepare.return_value = planning_result

    failed_execution = ExecutionReport(
        plan_summary="Attempt 1",
        status=RunStatus.FAILED,
        generated_code="bad code",
        evaluation_status=EvaluationStatus.NOT_PERFORMED,
        failure_kind=FailureKind.EXECUTION_ERROR,
        error_message="Runtime error",
        execution_duration_s=1.0,
    )
    failed_evaluation = ExecutionReport(
        plan_summary="Attempt 2",
        status=RunStatus.FAILED,
        generated_code="wrong code",
        evaluation_status=EvaluationStatus.FAILED,
        evaluation_report=EvaluationReport(passed=False, failed_criteria=("Tests failed",)),
        failure_kind=FailureKind.EVALUATION_FAILED,
        error_message="Evaluation failed",
        execution_duration_s=1.0,
    )
    succeeded = ExecutionReport(
        plan_summary="Attempt 3",
        status=RunStatus.SUCCEEDED,
        generated_code="good code",
        solution_target_files=("src/auth.py",),
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )
    controller.execute.side_effect = [failed_execution, failed_evaluation, succeeded]
    feedback_builder.build.side_effect = [
        RetryFeedback(attempt_number=1, failure_message="Runtime error"),
        RetryFeedback(attempt_number=2, failure_message="Evaluation failed"),
    ]

    result = agent.run("Fix auth", Path("project"))

    applier_mock = cast(Mock, agent.file_applier)
    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 3
    applier_mock.capture_snapshot.assert_called_once()
    applier_mock.apply.assert_called_once()


def test_agent_never_applies_when_execution_or_evaluation_fails(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, feedback_builder = coding_agent
    planner.prepare.return_value = planning_result

    controller.execute.return_value = ExecutionReport(
        plan_summary="Failed",
        status=RunStatus.FAILED,
        generated_code="def auth(): return False",
        evaluation_status=EvaluationStatus.FAILED,
        evaluation_report=EvaluationReport(passed=False),
        failure_kind=FailureKind.EVALUATION_FAILED,
        error_message="Evaluation failed",
        execution_duration_s=1.0,
    )
    feedback_builder.build.return_value = RetryFeedback(attempt_number=1)

    result = agent.run("Fix auth", Path("project"))

    assert result.status == RunStatus.FAILED
    cast(Mock, agent.file_applier).apply.assert_not_called()


def test_agent_returns_failure_on_application_conflict_without_retry(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, _ = coding_agent
    planner.prepare.return_value = planning_result

    controller.execute.return_value = ExecutionReport(
        plan_summary="Success in sandbox",
        status=RunStatus.SUCCEEDED,
        generated_code="def authenticate(): return True",
        solution_target_files=("src/auth.py",),
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )
    cast(Mock, agent.file_applier).apply.side_effect = FileApplicationConflictError(
        "Target changed concurrently"
    )

    observed: list[AttemptRecord] = []
    result = agent.run("Fix auth", Path("project"), on_attempt_complete=observed.append)

    assert result.status == RunStatus.FAILED
    assert result.error_message == "Target changed concurrently"
    assert len(result.attempts) == 1
    assert controller.execute.call_count == 1
    assert len(observed) == 1
    assert observed[0].failure_message == "Target changed concurrently"


def test_agent_returns_failure_on_application_security_error(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, _ = coding_agent
    planner.prepare.return_value = planning_result
    applier_mock = cast(Mock, agent.file_applier)
    applier_mock.capture_snapshot.side_effect = FileApplicationSecurityError(
        "Target escapes repository"
    )

    observed: list[AttemptRecord] = []
    result = agent.run("Fix auth", Path("project"), on_attempt_complete=observed.append)

    assert result.status == RunStatus.FAILED
    assert result.error_message == "Target escapes repository"
    assert len(observed) == 1
    controller.execute.assert_not_called()
    applier_mock.apply.assert_not_called()


def test_agent_rejects_missing_generated_code_and_multiple_targets(
    coding_agent: tuple[CodingAgent, Mock, Mock, Mock, Mock, Mock],
    planning_result: PlanningResult,
) -> None:
    agent, _, _, planner, controller, _ = coding_agent
    planner.prepare.return_value = planning_result

    applier_mock = cast(Mock, agent.file_applier)

    # 1. Execution succeeds without generated code
    controller.execute.return_value = ExecutionReport(
        plan_summary="Empty code",
        status=RunStatus.SUCCEEDED,
        generated_code=None,
        solution_target_files=("src/auth.py",),
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )
    missing_code_result = agent.run("Fix auth", Path("project"))
    assert missing_code_result.status == RunStatus.FAILED
    assert missing_code_result.error_message is not None
    assert "missing or empty" in missing_code_result.error_message
    applier_mock.apply.assert_not_called()

    # 2. Execution report claims multiple targets
    controller.execute.return_value = ExecutionReport(
        plan_summary="Too many targets",
        status=RunStatus.SUCCEEDED,
        generated_code="def auth(): return True",
        solution_target_files=("src/auth.py", "src/other.py"),
        evaluation_status=EvaluationStatus.PASSED,
        evaluation_report=EvaluationReport(passed=True),
        execution_duration_s=1.0,
    )
    multi_target_result = agent.run("Fix auth", Path("project"))
    assert multi_target_result.status == RunStatus.FAILED
    assert multi_target_result.error_message is not None
    assert "more than one target" in multi_target_result.error_message
    applier_mock.apply.assert_not_called()

    # 3. Plan itself has multiple GENERATE targets (e.g. if validator bypassed)
    multi_plan = PlanningResult(
        plan=ExecutionPlan(
            plan_summary="Multi target plan",
            steps=(
                ExecutionStep(
                    step_id="generate",
                    step_type=ExecutionStepType.GENERATE,
                    description="Generate",
                    target_files=("src/auth.py", "src/other.py"),
                ),
            ),
        ),
        sandbox_config=SandboxConfig(),
    )
    planner.prepare.return_value = multi_plan
    multi_plan_result = agent.run("Fix auth", Path("project"))
    assert multi_plan_result.status == RunStatus.FAILED
    assert multi_plan_result.error_message is not None
    assert "exactly one GENERATE step with one target" in multi_plan_result.error_message
    applier_mock.apply.assert_not_called()
