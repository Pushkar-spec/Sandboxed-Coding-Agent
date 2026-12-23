import json
from collections.abc import Mapping
from pathlib import Path

from codeagent.application.code_generator import CodeGenerator
from codeagent.application.execution.execution_controller import ExecutionController
from codeagent.application.execution.execution_planner import ExecutionPlanner
from codeagent.application.execution.plan_validator import PlanValidator
from codeagent.application.execution.planning_pipeline import PlanningPipeline
from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.execution.runtime_monitor import RuntimeMonitor
from codeagent.application.execution.workspace_manager import ExecutionWorkspaceManager
from codeagent.application.repository_discovery.content_reader import FileContentReader
from codeagent.application.repository_discovery.discovery import RepositoryDiscovery
from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.application.repository_discovery.sensitive_file_filter import SensitiveFileFilter
from codeagent.application.task_analyzer import TaskAnalyzer
from codeagent.application.test_suite_runner import TRUSTED_REPORT_FILENAME, TestSuiteRunner
from codeagent.application.testing.test_execution_pipeline import TestExecutionPipeline
from codeagent.application.testing.test_generator import TestGenerator
from codeagent.application.testing.test_harness_validator import TestHarnessValidator
from codeagent.domain.model import EvaluationStatus, RunStatus, SandboxConfig, SandboxResult
from codeagent.evaluation.evaluator import Evaluator
from codeagent.evaluation.test_report_parser import TestReportParser
from codeagent.llm.fake_llm import FakeLLM


class RecordingRepositoryDiscovery(RepositoryDiscovery):
    """Wrap RepositoryDiscovery to record the exact task string received."""

    def __init__(self) -> None:
        super().__init__()
        self.received_tasks: list[str] = []

    def discover(self, root: Path, task: str) -> RepositoryContext:
        self.received_tasks.append(task)
        return super().discover(root, task)


class FakePipelineSandbox:
    """Fake sandbox simulating solution execution and trusted test outcome output."""

    def run(
        self,
        code: str,
        workdir: Path,
        config: SandboxConfig,
        *,
        read_only_files: Mapping[str, str] | None = None,
    ) -> SandboxResult:
        if read_only_files is not None:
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

        return SandboxResult(stdout="3", exit_code=0, duration_s=0.1)


def test_normalized_task_flows_from_analyzer_to_discovery_planning_and_execution(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "calculator.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("API_KEY=secret\n", encoding="utf-8")

    raw_user_request = "   Please help fix the calculator addition helper asap!!   "
    normalized_task_text = "Fix the calculator addition function"

    analysis_json = json.dumps(
        {
            "normalized_task": normalized_task_text,
            "complexity": "simple",
            "acceptance_criteria": ["add(1, 2) returns 3"],
            "assumptions": [],
            "expected_artifacts": [],
            "unresolved_ambiguities": [],
        }
    )
    plan_json = json.dumps(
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
                    "depends_on": ["generate"],
                },
                {
                    "step_id": "test",
                    "step_type": "test",
                    "description": "Test calculator solution",
                    "depends_on": ["execute"],
                },
            ],
        }
    )
    solution_code = "def add(a: int, b: int) -> int:\n    return a + b\n\nprint(add(1, 2))\n"
    test_code = "from solution import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"

    analyzer = TaskAnalyzer(llm=FakeLLM([analysis_json]))
    discovery = RecordingRepositoryDiscovery()
    planning_pipeline = PlanningPipeline(
        execution_planner=ExecutionPlanner(llm=FakeLLM([plan_json])),
        plan_validator=PlanValidator(),
        resource_policy=ResourcePolicy(),
    )

    sandbox = FakePipelineSandbox()
    workspace_manager = ExecutionWorkspaceManager()
    controller = ExecutionController(
        code_generator=CodeGenerator(llm=FakeLLM([solution_code])),
        sandbox=sandbox,
        runtime_monitor=RuntimeMonitor(),
        test_execution_pipeline=TestExecutionPipeline(
            test_generator=TestGenerator(llm=FakeLLM([test_code])),
            test_harness_validator=TestHarnessValidator(),
            test_suite_runner=TestSuiteRunner(
                sandbox=sandbox,
                workspace_manager=workspace_manager,
            ),
        ),
        test_report_parser=TestReportParser(),
        evaluator=Evaluator(),
        content_reader=FileContentReader(),
        sensitive_file_filter=SensitiveFileFilter(),
        workspace_manager=workspace_manager,
    )

    task_spec = analyzer.analyze(raw_user_request)
    assert task_spec.task == normalized_task_text
    assert task_spec.original_task == raw_user_request.strip()

    repository_context = discovery.discover(tmp_path, task_spec.task)
    assert discovery.received_tasks == [normalized_task_text]
    assert repository_context.task == normalized_task_text
    assert Path("src/calculator.py") in repository_context.readable_files
    assert Path(".env") not in repository_context.readable_files

    planning_result = planning_pipeline.prepare(
        task_spec=task_spec,
        repository_context=repository_context,
    )
    assert planning_result.sandbox_config.timeout_s == 15

    execution_report = controller.execute(
        task_spec=task_spec,
        planning_result=planning_result,
        repository_context=repository_context,
    )
    assert execution_report.status == RunStatus.SUCCEEDED
    assert execution_report.evaluation_status == EvaluationStatus.PASSED
    assert execution_report.evaluation_report is not None
    assert execution_report.evaluation_report.passed is True
