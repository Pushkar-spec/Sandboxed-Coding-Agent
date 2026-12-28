import json
from collections.abc import Mapping
from pathlib import Path

from codeagent.application.code_generator import CodeGenerator
from codeagent.application.coding_agent import CodingAgent
from codeagent.application.execution.execution_controller import ExecutionController
from codeagent.application.execution.execution_planner import ExecutionPlanner
from codeagent.application.execution.plan_validator import PlanValidator
from codeagent.application.execution.planning_pipeline import PlanningPipeline
from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.execution.retry_feedback_builder import RetryFeedbackBuilder
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.application.execution.workspace_manager import ExecutionWorkspaceManager
from codeagent.application.repository_discovery.content_reader import FileContentReader
from codeagent.application.repository_discovery.discovery import RepositoryDiscovery
from codeagent.application.repository_discovery.sensitive_file_filter import SensitiveFileFilter
from codeagent.application.repository_file_applier import RepositoryFileApplier
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.application.test_suite_runner import TRUSTED_REPORT_FILENAME, TestSuiteRunner
from codeagent.application.testing.test_execution_pipeline import TestExecutionPipeline
from codeagent.application.testing.test_generator import TestGenerator
from codeagent.application.testing.test_harness_validator import TestHarnessValidator
from codeagent.domain.model import (
    Complexity,
    EvaluationStatus,
    ExecutionStepStatus,
    FailureKind,
    RunStatus,
    SandboxConfig,
    SandboxResult,
)
from codeagent.domain.profiles import PROFILES
from codeagent.evaluation.evaluator import Evaluator
from codeagent.evaluation.test_report_parser import TestReportParser
from codeagent.llm.fake_llm import FakeLLM

_ANALYSIS = json.dumps(
    {
        "normalized_task": "Fix the calculator addition function",
        "complexity": "simple",
        "acceptance_criteria": ["add(1, 2) returns 3"],
        "assumptions": [],
        "expected_artifacts": [],
        "unresolved_ambiguities": [],
    }
)

_PLAN = json.dumps(
    {
        "plan_summary": "Update and verify calculator addition",
        "steps": [
            {
                "step_id": "inspect",
                "step_type": "inspect",
                "description": "Inspect calculator.py",
                "target_files": ["src/calculator.py"],
                "depends_on": [],
            },
            {
                "step_id": "generate",
                "step_type": "generate",
                "description": "Generate calculator solution",
                "target_files": ["src/calculator.py"],
                "depends_on": ["inspect"],
            },
            {
                "step_id": "execute",
                "step_type": "execute",
                "description": "Run calculator solution",
                "target_files": [],
                "depends_on": ["generate"],
            },
            {
                "step_id": "test",
                "step_type": "test",
                "description": "Test calculator solution",
                "target_files": [],
                "depends_on": ["execute"],
            },
        ],
    }
)

_SOLUTION = "def add(a: int, b: int) -> int:\n    return a + b\n\nprint(add(1, 2))"

_TEST_HARNESS = "from solution import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"


class FakeCodingAgentSandbox:
    """Fake sandbox for solution execution and trusted pytest outcome reports."""

    def __init__(self, solution_exit_codes: list[int]) -> None:
        self.solution_exit_codes = list(solution_exit_codes)
        self.solution_runs = 0
        self.test_runs = 0

    def run(
        self,
        code: str,
        workdir: Path,
        config: SandboxConfig,
        *,
        read_only_files: Mapping[str, str] | None = None,
    ) -> SandboxResult:
        if read_only_files is not None:
            self.test_runs += 1
            payload = {
                "format": "pytest_outcomes_v1",
                "tampered": False,
                "pytest_exit_code": 0,
                "runner_error": None,
                "cases": [
                    {"name": "test_add", "outcome": "passed", "message": ""},
                ],
            }
            (workdir / TRUSTED_REPORT_FILENAME).write_text(
                json.dumps(payload),
                encoding="utf-8",
            )
            return SandboxResult(stdout="1 passed", exit_code=0, duration_s=0.1)

        self.solution_runs += 1
        exit_code = self.solution_exit_codes.pop(0) if self.solution_exit_codes else 0

        if exit_code == 0:
            return SandboxResult(stdout="3", exit_code=0, duration_s=0.1)

        return SandboxResult(
            stdout="",
            stderr="Simulated solution execution failure",
            exit_code=exit_code,
            duration_s=0.1,
        )


def _create_repository(root: Path) -> None:
    source_dir = root / "src"
    source_dir.mkdir()
    (source_dir / "calculator.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n",
        encoding="utf-8",
    )
    (root / ".env").write_text(
        "API_KEY=must-not-enter-repository-context\n",
        encoding="utf-8",
    )


def _build_agent(
    solution_exit_codes: list[int],
) -> tuple[CodingAgent, FakeLLM, FakeCodingAgentSandbox]:
    """Build real application components around deterministic test adapters."""

    responses = [_ANALYSIS]
    for exit_code in solution_exit_codes:
        responses.extend([_PLAN, _SOLUTION])
        if exit_code == 0:
            responses.append(_TEST_HARNESS)

    llm = FakeLLM(responses)
    sandbox = FakeCodingAgentSandbox(solution_exit_codes)

    sensitive_file_filter = SensitiveFileFilter()
    resource_policy = ResourcePolicy()
    workspace_manager = ExecutionWorkspaceManager(
        sensitive_file_filter=sensitive_file_filter,
    )

    task_analyzer = TaskAnalyzer(llm=llm)
    repository_discovery = RepositoryDiscovery(
        sensitive_file_filter=sensitive_file_filter,
    )
    planning_pipeline = PlanningPipeline(
        execution_planner=ExecutionPlanner(llm=llm),
        plan_validator=PlanValidator(
            sensitive_file_filter=sensitive_file_filter,
        ),
        resource_policy=resource_policy,
    )

    test_execution_pipeline = TestExecutionPipeline(
        test_generator=TestGenerator(llm=llm),
        test_harness_validator=TestHarnessValidator(),
        test_suite_runner=TestSuiteRunner(
            sandbox=sandbox,
            workspace_manager=workspace_manager,
            resource_policy=resource_policy,
        ),
    )

    execution_controller = ExecutionController(
        code_generator=CodeGenerator(llm=llm),
        sandbox=sandbox,
        runtime_monitor=RuntimeMonitor(),
        test_execution_pipeline=test_execution_pipeline,
        test_report_parser=TestReportParser(),
        evaluator=Evaluator(),
        content_reader=FileContentReader(),
        sensitive_file_filter=sensitive_file_filter,
        resource_policy=resource_policy,
        workspace_manager=workspace_manager,
    )

    agent = CodingAgent(
        task_analyzer=task_analyzer,
        repository_discovery=repository_discovery,
        planning_pipeline=planning_pipeline,
        execution_controller=execution_controller,
        retry_feedback_builder=RetryFeedbackBuilder(),
        resource_policy=resource_policy,
        file_applier=RepositoryFileApplier(sensitive_file_filter=sensitive_file_filter),
    )

    return agent, llm, sandbox


def test_coding_agent_completes_full_workflow(tmp_path: Path) -> None:
    _create_repository(tmp_path)
    agent, _, sandbox = _build_agent([0])

    result = agent.run(
        task="Please help fix the calculator addition helper asap!!",
        repository_root=tmp_path,
    )

    assert result.status == RunStatus.SUCCEEDED
    assert result.task_spec.task == "Fix the calculator addition function"
    assert len(result.attempts) == 1
    assert result.attempts[0].attempt_number == 1
    assert result.attempts[0].failure_message is None
    assert result.final_code == _SOLUTION
    assert result.attempts[0].generated_code == _SOLUTION
    assert result.attempts[0].generated_tests == _TEST_HARNESS.strip()
    assert result.attempts[0].solution_target_files == ("src/calculator.py",)
    assert result.error_message is None
    assert sandbox.solution_runs == 1
    assert sandbox.test_runs == 1


def test_coding_agent_retries_after_execution_failure_and_passes_feedback(
    tmp_path: Path,
) -> None:
    _create_repository(tmp_path)
    agent, llm, sandbox = _build_agent([1, 0])

    result = agent.run(
        task="Please help fix the calculator addition helper asap!!",
        repository_root=tmp_path,
    )

    assert result.status == RunStatus.SUCCEEDED
    assert len(result.attempts) == 2
    assert result.attempts[0].attempt_number == 1
    assert result.attempts[0].failure_message is not None
    assert result.attempts[1].attempt_number == 2
    assert result.attempts[1].failure_message is None
    assert result.final_code == _SOLUTION
    assert sandbox.solution_runs == 2
    assert sandbox.test_runs == 1

    planner_calls = [
        messages[0].content
        for system, messages in llm.calls
        if system == ExecutionPlanner.SYSTEM_PROMPT
    ]
    assert len(planner_calls) == 2

    retry_payload = json.loads(planner_calls[1])
    assert len(retry_payload["retry_feedback"]) == 1
    assert retry_payload["retry_feedback"][0]["attempt_number"] == 1


def test_coding_agent_stops_after_simple_profile_attempt_limit(
    tmp_path: Path,
) -> None:
    _create_repository(tmp_path)
    # The analyzer fixture classifies this task as SIMPLE.
    max_attempts = PROFILES[Complexity.SIMPLE].max_attempts
    agent, _, sandbox = _build_agent([1] * max_attempts)

    result = agent.run(
        task="Please help fix the calculator addition helper asap!!",
        repository_root=tmp_path,
    )

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == max_attempts
    assert [attempt.attempt_number for attempt in result.attempts] == list(
        range(1, max_attempts + 1)
    )
    assert sandbox.solution_runs == max_attempts
    assert sandbox.test_runs == 0
    assert result.error_message is not None


def _build_agent_with_custom_responses(
    responses: list[str],
    *,
    solution_exit_codes: list[int] | None = None,
    test_outcomes: list[dict[str, str]] | None = None,
) -> tuple[CodingAgent, FakeCodingAgentSandbox]:
    class CustomSandbox(FakeCodingAgentSandbox):
        def run(
            self,
            code: str,
            workdir: Path,
            config: SandboxConfig,
            *,
            read_only_files: Mapping[str, str] | None = None,
        ) -> SandboxResult:
            if read_only_files is not None and test_outcomes is not None:
                self.test_runs += 1
                failed = any(case["outcome"] != "passed" for case in test_outcomes)
                payload = {
                    "format": "pytest_outcomes_v1",
                    "tampered": False,
                    "pytest_exit_code": 1 if failed else 0,
                    "runner_error": None,
                    "cases": test_outcomes,
                }
                (workdir / TRUSTED_REPORT_FILENAME).write_text(
                    json.dumps(payload),
                    encoding="utf-8",
                )
                return SandboxResult(
                    stdout="failed" if failed else "passed",
                    exit_code=1 if failed else 0,
                    duration_s=0.1,
                )
            return super().run(code, workdir, config, read_only_files=read_only_files)

    sandbox = CustomSandbox(solution_exit_codes or [])
    llm = FakeLLM(responses)
    sensitive_file_filter = SensitiveFileFilter()
    resource_policy = ResourcePolicy()
    workspace_manager = ExecutionWorkspaceManager(
        sensitive_file_filter=sensitive_file_filter,
    )
    analyzer = TaskAnalyzer(llm=llm)
    discovery = RepositoryDiscovery(sensitive_file_filter=sensitive_file_filter)
    planner = PlanningPipeline(
        execution_planner=ExecutionPlanner(llm=llm),
        plan_validator=PlanValidator(),
        resource_policy=resource_policy,
    )
    controller = ExecutionController(
        code_generator=CodeGenerator(llm=llm),
        sandbox=sandbox,
        runtime_monitor=RuntimeMonitor(),
        test_execution_pipeline=TestExecutionPipeline(
            test_generator=TestGenerator(llm=llm),
            test_harness_validator=TestHarnessValidator(),
            test_suite_runner=TestSuiteRunner(
                sandbox=sandbox,
                workspace_manager=workspace_manager,
            ),
        ),
        test_report_parser=TestReportParser(),
        evaluator=Evaluator(),
        content_reader=FileContentReader(),
        sensitive_file_filter=sensitive_file_filter,
        resource_policy=resource_policy,
        workspace_manager=workspace_manager,
    )
    agent = CodingAgent(
        task_analyzer=analyzer,
        repository_discovery=discovery,
        planning_pipeline=planner,
        execution_controller=controller,
        retry_feedback_builder=RetryFeedbackBuilder(),
        resource_policy=resource_policy,
        file_applier=RepositoryFileApplier(sensitive_file_filter=sensitive_file_filter),
    )
    return agent, sandbox


def test_integration_incomplete_plan_rejected_before_sandbox_execution(
    tmp_path: Path,
) -> None:
    _create_repository(tmp_path)
    incomplete_plan = json.dumps(
        {
            "plan_summary": "Inspect and generate only",
            "steps": [
                {
                    "step_id": "inspect",
                    "step_type": "inspect",
                    "description": "Inspect calculator.py",
                    "target_files": ["src/calculator.py"],
                    "depends_on": [],
                },
                {
                    "step_id": "generate",
                    "step_type": "generate",
                    "description": "Generate solution",
                    "target_files": ["src/calculator.py"],
                    "depends_on": ["inspect"],
                },
            ],
        }
    )
    max_attempts = PROFILES[Complexity.SIMPLE].max_attempts
    agent, sandbox = _build_agent_with_custom_responses(
        [_ANALYSIS] + [incomplete_plan] * max_attempts
    )

    result = agent.run(
        task="Please help fix the calculator addition helper asap!!",
        repository_root=tmp_path,
    )

    assert result.status == RunStatus.FAILED
    assert len(result.attempts) == max_attempts
    assert all(attempt.failure_kind == FailureKind.GENERATION_ERROR for attempt in result.attempts)
    assert all(
        attempt.failure_message is not None and "EXECUTE step" in attempt.failure_message
        for attempt in result.attempts
    )
    assert sandbox.solution_runs == 0
    assert sandbox.test_runs == 0


def test_integration_execution_failure_prevents_testing_and_evaluation(
    tmp_path: Path,
) -> None:
    _create_repository(tmp_path)
    max_attempts = PROFILES[Complexity.SIMPLE].max_attempts
    responses = [_ANALYSIS]
    for _ in range(max_attempts):
        responses.extend([_PLAN, _SOLUTION])

    agent, sandbox = _build_agent_with_custom_responses(
        responses,
        solution_exit_codes=[1] * max_attempts,
    )

    result = agent.run(
        task="Please help fix the calculator addition helper asap!!",
        repository_root=tmp_path,
    )

    assert result.status == RunStatus.FAILED
    assert sandbox.solution_runs == max_attempts
    assert sandbox.test_runs == 0
    for attempt in result.attempts:
        assert [step.status for step in attempt.step_results] == [
            ExecutionStepStatus.SUCCEEDED,
            ExecutionStepStatus.SUCCEEDED,
            ExecutionStepStatus.FAILED,
            ExecutionStepStatus.BLOCKED,
        ]
        assert attempt.evaluation_status == EvaluationStatus.NOT_PERFORMED


def test_integration_test_failure_prevents_overall_success(
    tmp_path: Path,
) -> None:
    _create_repository(tmp_path)
    max_attempts = PROFILES[Complexity.SIMPLE].max_attempts
    responses = [_ANALYSIS]
    for _ in range(max_attempts):
        responses.extend([_PLAN, _SOLUTION, _TEST_HARNESS])

    agent, sandbox = _build_agent_with_custom_responses(
        responses,
        solution_exit_codes=[0] * max_attempts,
        test_outcomes=[
            {"name": "test_add", "outcome": "failed", "message": "AssertionError: 1 - 2 != 3"},
        ],
    )

    result = agent.run(
        task="Please help fix the calculator addition helper asap!!",
        repository_root=tmp_path,
    )

    assert result.status == RunStatus.FAILED
    assert sandbox.solution_runs == max_attempts
    assert sandbox.test_runs == max_attempts
    for attempt in result.attempts:
        assert attempt.generated_code == _SOLUTION
        assert attempt.generated_tests == _TEST_HARNESS.strip()
        assert attempt.test_report is not None
        assert attempt.test_report.failed_tests == 1
        assert attempt.evaluation_status == EvaluationStatus.NOT_PERFORMED
