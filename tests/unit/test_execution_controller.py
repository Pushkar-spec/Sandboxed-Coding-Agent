from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from codeagent.application.execution.execution_controller import ExecutionController
from codeagent.application.repository_discovery.models import (
    FileContent,
    RepositoryContext,
)
from codeagent.application.repository_discovery.sensitive_file_filter import (
    SensitiveFileFilter,
)
from codeagent.domain.model import (
    EvaluationReport,
    ExecutionPlan,
    ExecutionStep,
    ExecutionStepStatus,
    ExecutionStepType,
    PlanningResult,
    RunStatus,
    RuntimeReport,
    SandboxConfig,
    SandboxResult,
    TaskSpec,
    TestSuiteReport,
)

SOLUTION_CODE = "def add(a, b):\n    return a + b"


@pytest.fixture
def setup_controller(tmp_path: Path) -> dict[str, Any]:
    task_spec = TaskSpec(task="Create a calculator")

    repository_context = RepositoryContext(
        root=tmp_path,
        task="Create a calculator",
    )

    sandbox_result = SandboxResult(
        stdout="Hello World",
        exit_code=0,
        duration_s=1.0,
    )

    runtime_report = RuntimeReport(
        sandbox_result=sandbox_result,
        status=RunStatus.SUCCEEDED,
    )

    test_report = TestSuiteReport(
        passed=True,
        total_tests=2,
        passed_tests=2,
        failed_tests=0,
    )

    evaluation_report = EvaluationReport(passed=True)

    code_generator = MagicMock()
    code_generator.generate.return_value = SOLUTION_CODE

    sandbox = MagicMock()
    sandbox.run.return_value = sandbox_result

    runtime_monitor = MagicMock()
    runtime_monitor.monitor.return_value = runtime_report

    test_execution_pipeline = MagicMock()
    test_execution_pipeline.run.return_value = SandboxResult(
        stdout="pytest: 2 passed",
        exit_code=0,
    )

    test_report_parser = MagicMock()
    test_report_parser.parse.return_value = test_report

    evaluator = MagicMock()
    evaluator.evaluate.return_value = evaluation_report

    content_reader = MagicMock()
    sensitive_file_filter = MagicMock()

    controller = ExecutionController(
        code_generator=code_generator,
        sandbox=sandbox,
        runtime_monitor=runtime_monitor,
        test_execution_pipeline=test_execution_pipeline,
        test_report_parser=test_report_parser,
        evaluator=evaluator,
        content_reader=content_reader,
        sensitive_file_filter=sensitive_file_filter,
    )

    planning_result = PlanningResult(
        plan=ExecutionPlan(
            plan_summary="Generate, execute and test a calculator",
            steps=(
                ExecutionStep(
                    step_id="generate",
                    step_type=ExecutionStepType.GENERATE,
                    description="Generate solution code",
                ),
                ExecutionStep(
                    step_id="execute",
                    step_type=ExecutionStepType.EXECUTE,
                    description="Execute generated code",
                    depends_on=("generate",),
                ),
                ExecutionStep(
                    step_id="test",
                    step_type=ExecutionStepType.TEST,
                    description="Run generated tests",
                    depends_on=("execute",),
                ),
            ),
        ),
        sandbox_config=SandboxConfig(),
    )

    return {
        "controller": controller,
        "task_spec": task_spec,
        "repository_context": repository_context,
        "planning_result": planning_result,
        "code_generator": code_generator,
        "sandbox": sandbox,
        "runtime_monitor": runtime_monitor,
        "test_execution_pipeline": test_execution_pipeline,
        "test_report_parser": test_report_parser,
        "evaluator": evaluator,
        "runtime_report": runtime_report,
    }


def test_controller_successful_execution(setup_controller: dict[str, Any]) -> None:
    data = setup_controller

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    assert report.status == RunStatus.SUCCEEDED

    assert len(report.step_results) == 3

    assert all(result.status == ExecutionStepStatus.SUCCEEDED for result in report.step_results)

    data["code_generator"].generate.assert_called_once()
    data["sandbox"].run.assert_called_once()
    data["test_execution_pipeline"].run.assert_called_once()
    data["test_report_parser"].parse.assert_called_once()
    data["evaluator"].evaluate.assert_called_once()


def test_controller_generation_failure_blocks_remaining_steps(
    setup_controller: dict[str, Any],
) -> None:
    data = setup_controller

    data["code_generator"].generate.side_effect = RuntimeError("LLM generation failed")

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    assert report.status == RunStatus.FAILED

    results = {result.step_id: result for result in report.step_results}

    assert results["generate"].status == ExecutionStepStatus.FAILED
    assert results["execute"].status == ExecutionStepStatus.BLOCKED
    assert results["test"].status == ExecutionStepStatus.BLOCKED

    data["sandbox"].run.assert_not_called()
    data["test_execution_pipeline"].run.assert_not_called()


def test_controller_runtime_failure_blocks_tests(setup_controller: dict[str, Any]) -> None:
    data = setup_controller

    failed_runtime_report = RuntimeReport(
        sandbox_result=SandboxResult(
            exit_code=1,
            stderr="Runtime error",
        ),
        status=RunStatus.FAILED,
        failure_message="Runtime error",
    )

    data["runtime_monitor"].monitor.return_value = failed_runtime_report

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    results = {result.step_id: result for result in report.step_results}

    assert report.status == RunStatus.FAILED
    assert results["generate"].status == ExecutionStepStatus.SUCCEEDED
    assert results["execute"].status == ExecutionStepStatus.FAILED
    assert results["test"].status == ExecutionStepStatus.BLOCKED

    data["test_execution_pipeline"].run.assert_not_called()
    data["evaluator"].evaluate.assert_not_called()


def test_controller_test_failure_returns_failed_report(setup_controller: dict[str, Any]) -> None:
    data = setup_controller

    failed_test_report = TestSuiteReport(
        passed=False,
        total_tests=2,
        passed_tests=1,
        failed_tests=1,
    )

    data["test_report_parser"].parse.return_value = failed_test_report

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    results = {result.step_id: result for result in report.step_results}

    assert report.status == RunStatus.FAILED
    assert results["generate"].status == ExecutionStepStatus.SUCCEEDED
    assert results["execute"].status == ExecutionStepStatus.SUCCEEDED
    assert results["test"].status == ExecutionStepStatus.FAILED

    data["evaluator"].evaluate.assert_not_called()


def test_controller_resolves_out_of_order_dependencies(setup_controller: dict[str, Any]) -> None:
    data = setup_controller

    # Deliberately place steps in the wrong order.
    out_of_order_plan = ExecutionPlan(
        plan_summary="Test dependency scheduling",
        steps=(
            ExecutionStep(
                step_id="test",
                step_type=ExecutionStepType.TEST,
                description="Run tests",
                depends_on=("execute",),
            ),
            ExecutionStep(
                step_id="execute",
                step_type=ExecutionStepType.EXECUTE,
                description="Execute solution",
                depends_on=("generate",),
            ),
            ExecutionStep(
                step_id="generate",
                step_type=ExecutionStepType.GENERATE,
                description="Generate solution",
            ),
        ),
    )

    data["planning_result"] = PlanningResult(
        plan=out_of_order_plan,
        sandbox_config=SandboxConfig(),
    )

    execution_order = []

    data["code_generator"].generate.side_effect = lambda *args, **kwargs: (
        execution_order.append("generate") or SOLUTION_CODE
    )

    data["sandbox"].run.side_effect = lambda *args, **kwargs: (
        execution_order.append("execute") or SandboxResult(stdout="Hello", exit_code=0)
    )

    data["test_execution_pipeline"].run.side_effect = lambda *args, **kwargs: (
        execution_order.append("test") or SandboxResult(stdout="2 passed", exit_code=0)
    )

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    assert report.status == RunStatus.SUCCEEDED

    # Results remain in plan order, but execution follows dependencies.
    assert execution_order == ["generate", "execute", "test"]

    assert [result.step_id for result in report.step_results] == [
        "test",
        "execute",
        "generate",
    ]


def test_controller_evaluation_failure_returns_failed_report(
    setup_controller: dict[str, Any],
) -> None:
    data = setup_controller

    data["evaluator"].evaluate.side_effect = RuntimeError("Evaluation service unavailable")

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    assert report.status == RunStatus.FAILED
    assert report.error_message is not None
    assert "Evaluation service unavailable" in report.error_message


def test_controller_mounts_isolated_workspace_instead_of_repo_root(
    setup_controller: dict[str, Any],
    tmp_path: Path,
) -> None:
    data = setup_controller

    repo_root = tmp_path / "repo"
    (repo_root / "src").mkdir(parents=True)
    (repo_root / "src" / "app.py").write_text("print('approved')", encoding="utf-8")
    (repo_root / ".env").write_text("SECRET=topsecret", encoding="utf-8")
    (repo_root / "unapproved.py").write_text("print('unapproved')", encoding="utf-8")

    data["repository_context"] = RepositoryContext(
        root=repo_root,
        task="Create a calculator",
        discovered_files=(Path("src/app.py"), Path(".env"), Path("unapproved.py")),
        relevant_files=(Path("src/app.py"),),
        readable_files=(Path("src/app.py"),),
        modifiable_files=(Path("src/app.py"),),
        file_contents=(
            FileContent(path=Path("src/app.py"), content="print('approved')", size_bytes=17),
        ),
    )

    observed_workdir: Path | None = None
    observed_files: list[str] = []

    def fake_run(code: str, workdir: Path, config: SandboxConfig) -> SandboxResult:
        nonlocal observed_workdir
        observed_workdir = workdir
        observed_files.extend(
            p.relative_to(workdir).as_posix() for p in workdir.rglob("*") if p.is_file()
        )
        return SandboxResult(stdout="ok", exit_code=0, duration_s=0.5)

    data["sandbox"].run.side_effect = fake_run

    controller = ExecutionController(
        code_generator=data["code_generator"],
        sandbox=data["sandbox"],
        runtime_monitor=data["runtime_monitor"],
        test_execution_pipeline=data["test_execution_pipeline"],
        test_report_parser=data["test_report_parser"],
        evaluator=data["evaluator"],
        content_reader=MagicMock(),
        sensitive_file_filter=SensitiveFileFilter(),
    )

    report = controller.execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    assert report.status == RunStatus.SUCCEEDED
    assert observed_workdir is not None
    assert observed_workdir != repo_root.resolve()
    assert observed_files == ["src/app.py"]
    assert not observed_workdir.exists()


def test_controller_cleans_up_workspace_on_sandbox_exception(
    setup_controller: dict[str, Any],
    tmp_path: Path,
) -> None:
    data = setup_controller

    observed_workdir: Path | None = None

    def failing_run(code: str, workdir: Path, config: SandboxConfig) -> SandboxResult:
        nonlocal observed_workdir
        observed_workdir = workdir
        raise RuntimeError("Docker timed out")

    data["sandbox"].run.side_effect = failing_run

    report = data["controller"].execute(
        task_spec=data["task_spec"],
        planning_result=data["planning_result"],
        repository_context=data["repository_context"],
    )

    assert report.status == RunStatus.FAILED
    assert observed_workdir is not None
    assert not observed_workdir.exists()
