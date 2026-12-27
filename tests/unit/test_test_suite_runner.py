import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from codeagent.application.test_suite_runner import TRUSTED_REPORT_FILENAME, TestSuiteRunner
from codeagent.domain.model import SandboxConfig, SandboxResult, TestExecutionResult


class FakeSandbox:
    """Fake sandbox that inspects read-only files and simulates raw pytest outcomes."""

    def __init__(self, *, write_report: bool = True, tampered: bool = False) -> None:
        self.received_code: str | None = None
        self.received_workdir: Path | None = None
        self.received_config: SandboxConfig | None = None
        self.received_read_only_files: Mapping[str, str] | None = None
        self.write_report = write_report
        self.tampered = tampered

    def run(
        self,
        code: str,
        workdir: Path,
        config: SandboxConfig,
        *,
        read_only_files: Mapping[str, str] | None = None,
    ) -> SandboxResult:
        self.received_code = code
        self.received_workdir = workdir
        self.received_config = config
        self.received_read_only_files = read_only_files

        if self.write_report:
            payload = {
                "format": "pytest_outcomes_v1",
                "tampered": self.tampered,
                "pytest_exit_code": 0,
                "runner_error": None,
                "cases": [{"name": "test_add", "outcome": "passed", "message": ""}],
            }
            (workdir / TRUSTED_REPORT_FILENAME).write_text(
                json.dumps(payload),
                encoding="utf-8",
            )

        return SandboxResult(
            stdout="solution diagnostic print",
            exit_code=0,
            artifacts={
                TRUSTED_REPORT_FILENAME: 50,
            },
        )


def test_runner_stages_solution_and_tests_readonly_and_executes_runner() -> None:
    fake_sandbox = FakeSandbox()
    runner = TestSuiteRunner(sandbox=fake_sandbox)

    solution_code = "def add(a, b):\n    return a + b\n"
    test_harness = "from solution import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"
    config = SandboxConfig()

    result = runner.run(
        solution_code=solution_code,
        test_harness=test_harness,
        config=config,
    )

    assert isinstance(result, TestExecutionResult)
    assert result.generated_tests == test_harness
    assert fake_sandbox.received_read_only_files == {
        "solution.py": solution_code,
        "test_solution.py": test_harness,
    }
    assert fake_sandbox.received_code is not None
    assert "pytest" in fake_sandbox.received_code
    assert "REPORT_TOKEN" not in fake_sandbox.received_code
    assert result.expected_tests == ("test_add",)
    assert fake_sandbox.received_config == config
    assert result.raw_report is not None
    assert result.duplicate_reports is False
    assert result.sandbox_result.stdout == "solution diagnostic print"
    assert TRUSTED_REPORT_FILENAME not in result.sandbox_result.artifacts


def test_runner_flags_tampered_report_channel() -> None:
    fake_sandbox = FakeSandbox(tampered=True)
    runner = TestSuiteRunner(sandbox=fake_sandbox)

    result = runner.run(
        solution_code="print('fake')",
        test_harness="def test_x(): assert True",
        config=SandboxConfig(),
    )

    assert result.duplicate_reports is True
    assert result.report_error is not None
    assert result.raw_report is None


def test_runner_handles_missing_trusted_report() -> None:
    fake_sandbox = FakeSandbox(write_report=False)
    runner = TestSuiteRunner(sandbox=fake_sandbox)

    result = runner.run(
        solution_code="import os; os._exit(0)",
        test_harness="def test_x(): assert True",
        config=SandboxConfig(),
    )

    assert result.sandbox_result.exit_code == 0
    assert result.raw_report is None


def test_runner_cleans_up_temporary_workspace() -> None:
    fake_sandbox = FakeSandbox()
    runner = TestSuiteRunner(sandbox=fake_sandbox)

    runner.run(
        solution_code="print('Hello')",
        test_harness="def test_hello(): assert True",
        config=SandboxConfig(),
    )

    assert fake_sandbox.received_workdir is not None
    assert not fake_sandbox.received_workdir.exists()


def test_runner_cleans_up_workspace_on_exception() -> None:
    class FailingSandbox(FakeSandbox):
        def run(
            self,
            code: str,
            workdir: Path,
            config: SandboxConfig,
            *,
            read_only_files: Mapping[str, str] | None = None,
        ) -> SandboxResult:
            self.received_workdir = workdir
            raise RuntimeError("Container crashed")

    failing_sandbox = FailingSandbox()
    runner = TestSuiteRunner(sandbox=failing_sandbox)

    with pytest.raises(RuntimeError, match="Container crashed"):
        runner.run(
            solution_code="print('Hello')",
            test_harness="def test_hello(): assert True",
            config=SandboxConfig(),
        )

    assert failing_sandbox.received_workdir is not None
    assert not failing_sandbox.received_workdir.exists()
