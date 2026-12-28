from pathlib import Path
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from codeagent import app
from codeagent.domain.model import (
    AttemptRecord,
    EvaluationReport,
    EvaluationStatus,
    ExecutionStepResult,
    ExecutionStepStatus,
    ExecutionStepType,
    FailureKind,
    RunStatus,
    SandboxResult,
    TestFailure,
    TestSuiteReport,
)

runner = CliRunner()


def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "sandboxed ai coding agent" in result.stdout.lower()


def test_cli_run_invokes_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_agent = Mock()
    fake_agent.run.return_value = Mock(
        status=RunStatus.SUCCEEDED,
        attempts=(Mock(),),
        error_message=None,
    )

    monkeypatch.setattr(
        "codeagent.create_coding_agent",
        lambda settings: fake_agent,
    )

    result = runner.invoke(
        app,
        [
            "run",
            "--task",
            "Add input validation",
            "--repository",
            ".",
        ],
    )

    assert result.exit_code == 0
    fake_agent.run.assert_called_once()

    call_kwargs = fake_agent.run.call_args.kwargs
    assert call_kwargs["task"] == "Add input validation"
    assert isinstance(call_kwargs["repository_root"], Path)


def test_cli_returns_error_when_agent_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_agent = Mock()
    fake_agent.run.return_value = Mock(
        status=RunStatus.FAILED,
        attempts=(Mock(),),
        error_message="Execution failed",
    )

    monkeypatch.setattr(
        "codeagent.create_coding_agent",
        lambda settings: fake_agent,
    )

    result = runner.invoke(
        app,
        [
            "run",
            "--task",
            "Fix authentication",
            "--repository",
            ".",
        ],
    )

    assert result.exit_code == 1
    assert "Execution failed" in result.stdout


def test_cli_displays_attempt_step_and_runtime_diagnostics_without_leaking_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    solution_code = "def add(a: int, b: int) -> int:\n    return a - b\n" + ("# pad line\n" * 60)
    generated_tests = (
        "from solution import add\n\ndef test_add_positive():\n    assert add(1, 2) == 3\n"
    )
    attempt = AttemptRecord(
        attempt_number=1,
        generated_code=solution_code,
        generated_tests=generated_tests,
        solution_target_files=("calculator.py",),
        sandbox_result=SandboxResult(
            stdout="calculated=-1 GEMINI=should-never-appear-in-cli-output",
            stderr="AssertionError: expected 3",
            exit_code=1,
            duration_s=0.2,
        ),
        test_report=TestSuiteReport(
            passed=False,
            total_tests=3,
            passed_tests=1,
            failed_tests=2,
            failures=(
                TestFailure(test="test_add_positive", message="assert -1 == 3"),
                TestFailure(test="test_add_zero", message="assert 0 == 0"),
            ),
        ),
        evaluation=EvaluationReport(
            passed=False,
            failed_criteria=("All tests must pass",),
        ),
        evaluation_status=EvaluationStatus.FAILED,
        step_results=(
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
                error_message="Process exited with code 1",
            ),
            ExecutionStepResult(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                status=ExecutionStepStatus.FAILED,
            ),
        ),
        failure_kind=FailureKind.EXECUTION_ERROR,
        failure_message="Execution step failed",
    )

    fake_agent = Mock()
    fake_agent.run.return_value = Mock(
        status=RunStatus.FAILED,
        attempts=(attempt,),
        error_message="All attempts failed",
    )

    monkeypatch.setenv("GEMINI_API_KEY", "should-never-appear-in-cli-output")
    monkeypatch.setattr(
        "codeagent.create_coding_agent",
        lambda settings: fake_agent,
    )

    result = runner.invoke(
        app,
        [
            "run",
            "--task",
            "Fix calculator",
            "--repository",
            ".",
        ],
    )

    assert result.exit_code == 1
    assert "ATTEMPT 1" in result.stdout
    assert "GENERATED SOLUTION:" in result.stdout
    assert "File: calculator.py" in result.stdout
    assert solution_code.strip() in result.stdout
    assert "GENERATED TESTS:" in result.stdout
    assert generated_tests.strip() in result.stdout
    assert "EXECUTION:\nStatus: FAILED" in result.stdout
    assert result.stdout.count("TEST RESULTS:") == 1
    assert "TEST RESULTS:\nPassed: 1\nFailed: 2" in result.stdout
    assert "test_add_positive: assert -1 == 3" in result.stdout
    assert "EVALUATION:\nStatus: FAILED" in result.stdout
    assert "Failure category: EXECUTION_ERROR" in result.stdout
    assert "Failure reason: Execution step failed" in result.stdout
    assert "calculated=-1" in result.stdout
    assert "[REDACTED]" in result.stdout
    assert "AssertionError: expected 3" in result.stdout
    assert "Status: FAILED" in result.stdout
    assert "Attempts: 1" in result.stdout
    assert "should-never-appear-in-cli-output" not in result.stdout


def test_cli_displays_generation_failure_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempt = AttemptRecord(
        attempt_number=1,
        generated_code=None,
        generated_tests=None,
        step_results=(
            ExecutionStepResult(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                status=ExecutionStepStatus.FAILED,
                failure_kind=FailureKind.GENERATION_ERROR,
                error_message="Generated code cannot be empty.",
            ),
        ),
        failure_kind=FailureKind.GENERATION_ERROR,
        failure_message="Generated code cannot be empty.",
    )

    fake_agent = Mock()
    fake_agent.run.return_value = Mock(
        status=RunStatus.FAILED,
        attempts=(attempt,),
        error_message="Generated code cannot be empty.",
    )
    monkeypatch.setattr("codeagent.create_coding_agent", lambda settings: fake_agent)

    result = runner.invoke(
        app,
        ["run", "--task", "Fix calculator", "--repository", "."],
    )

    assert result.exit_code == 1
    assert "GENERATED SOLUTION:\nNot generated (Generated code cannot be empty.)" in result.stdout
    assert "GENERATED TESTS:\nNot generated" in result.stdout
    assert "EXECUTION:\nStatus: NOT RUN" in result.stdout
    assert "Failure category: GENERATION_ERROR" in result.stdout


def test_cli_streams_multiple_attempts_without_duplication_using_fake_pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json
    from collections.abc import Mapping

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
    from codeagent.application.repository_discovery.sensitive_file_filter import (
        SensitiveFileFilter,
    )
    from codeagent.application.repository_file_applier import RepositoryFileApplier
    from codeagent.application.task_analyzer import TaskAnalyzer
    from codeagent.application.test_suite_runner import TRUSTED_REPORT_FILENAME, TestSuiteRunner
    from codeagent.application.testing.test_execution_pipeline import TestExecutionPipeline
    from codeagent.application.testing.test_generator import TestGenerator
    from codeagent.application.testing.test_harness_validator import TestHarnessValidator
    from codeagent.evaluation.evaluator import Evaluator
    from codeagent.evaluation.test_report_parser import TestReportParser
    from codeagent.llm.fake_llm import FakeLLM

    (tmp_path / "calculator.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b\n",
        encoding="utf-8",
    )

    analysis_json = json.dumps(
        {
            "normalized_task": "Fix add in calculator.py",
            "complexity": "simple",
            "acceptance_criteria": ["add(2, 3) == 5"],
            "assumptions": [],
            "expected_artifacts": [],
            "unresolved_ambiguities": [],
        }
    )
    plan_json = json.dumps(
        {
            "plan_summary": "Fix and test calculator",
            "steps": [
                {
                    "step_id": "generate",
                    "step_type": "generate",
                    "description": "Generate solution",
                    "target_files": ["calculator.py"],
                    "depends_on": [],
                },
                {
                    "step_id": "execute",
                    "step_type": "execute",
                    "description": "Execute solution",
                    "target_files": [],
                    "depends_on": ["generate"],
                },
                {
                    "step_id": "test",
                    "step_type": "test",
                    "description": "Run tests",
                    "target_files": [],
                    "depends_on": ["execute"],
                },
            ],
        }
    )
    bad_solution = "def add(a: int, b: int) -> int:\n    return a - b"
    good_solution = "def add(a: int, b: int) -> int:\n    return a + b"
    generated_test = "from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"

    class FakeSandbox:
        def run(
            self,
            code: str,
            workdir: Path,
            config: object,
            *,
            read_only_files: Mapping[str, str] | None = None,
        ) -> SandboxResult:
            if read_only_files is not None:
                passed = "a + b" in read_only_files["solution.py"]
                payload = {
                    "format": "pytest_outcomes_v1",
                    "tampered": False,
                    "pytest_exit_code": 0 if passed else 1,
                    "runner_error": None,
                    "cases": [
                        {
                            "name": "test_add",
                            "outcome": "passed" if passed else "failed",
                            "message": "" if passed else "AssertionError: -1 != 5",
                        }
                    ],
                }
                (workdir / TRUSTED_REPORT_FILENAME).write_text(
                    json.dumps(payload),
                    encoding="utf-8",
                )
                return SandboxResult(
                    stdout="1 passed" if passed else "1 failed",
                    exit_code=0 if passed else 1,
                    duration_s=0.1,
                )
            return SandboxResult(stdout="ok", exit_code=0, duration_s=0.1)

    llm = FakeLLM(
        [
            analysis_json,
            plan_json,
            bad_solution,
            generated_test,
            plan_json,
            good_solution,
            generated_test,
        ]
    )
    sandbox = FakeSandbox()
    sensitive_filter = SensitiveFileFilter()
    policy = ResourcePolicy()
    workspace_manager = ExecutionWorkspaceManager(sensitive_file_filter=sensitive_filter)

    real_agent = CodingAgent(
        task_analyzer=TaskAnalyzer(llm=llm),
        repository_discovery=RepositoryDiscovery(sensitive_file_filter=sensitive_filter),
        planning_pipeline=PlanningPipeline(
            execution_planner=ExecutionPlanner(llm=llm),
            plan_validator=PlanValidator(),
            resource_policy=policy,
        ),
        execution_controller=ExecutionController(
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
            sensitive_file_filter=sensitive_filter,
            resource_policy=policy,
            workspace_manager=workspace_manager,
        ),
        retry_feedback_builder=RetryFeedbackBuilder(),
        resource_policy=policy,
        file_applier=RepositoryFileApplier(sensitive_file_filter=sensitive_filter),
    )

    monkeypatch.setattr("codeagent.create_coding_agent", lambda settings: real_agent)

    result = runner.invoke(
        app,
        ["run", "--task", "Fix add in calculator.py", "--repository", str(tmp_path)],
    )

    assert result.exit_code == 0
    assert (tmp_path / "calculator.py").read_text(encoding="utf-8") == good_solution
    assert result.stdout.count("ATTEMPT 1") == 1
    assert result.stdout.count("ATTEMPT 2") == 1
    attempt_1_idx = result.stdout.index("ATTEMPT 1")
    attempt_2_idx = result.stdout.index("ATTEMPT 2")
    assert attempt_1_idx < result.stdout.index("return a - b") < attempt_2_idx
    assert attempt_2_idx < result.stdout.index("return a + b")
    assert "Passed: 1" in result.stdout
    assert "Status: PASSED" in result.stdout
    assert "Status: SUCCEEDED" in result.stdout
