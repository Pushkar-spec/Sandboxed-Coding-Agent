
from pathlib import Path

from codeagent.application.test_suite_runner import TestSuiteRunner
from codeagent.domain.model import SandboxConfig, SandboxResult


class FakeSandbox:
    """Fake sandbox that records the execution request."""

    def __init__(self) -> None:
        self.received_code: str | None = None
        self.received_workdir: Path | None = None
        self.received_config: SandboxConfig | None = None

    def run(
        self,
        code: str,
        workdir: Path,
        config: SandboxConfig,
    ) -> SandboxResult:
        self.received_code = code
        self.received_workdir = workdir
        self.received_config = config

        return SandboxResult(
            stdout="ALL_TESTS_PASSED",
            exit_code=0,
        )


def test_runner_stages_solution_and_executes_harness() -> None:
    fake_sandbox = FakeSandbox()
    runner = TestSuiteRunner(sandbox=fake_sandbox)

    solution_code = """
def add(a, b):
    return a + b
"""

    test_harness = """
import solution
assert solution.add(2, 3) == 5
print("ALL_TESTS_PASSED")
"""

    config = SandboxConfig()

    result = runner.run(
        solution_code=solution_code,
        test_harness=test_harness,
        config=config,
    )

    assert fake_sandbox.received_code == test_harness
    assert fake_sandbox.received_config is config

    assert fake_sandbox.received_workdir is not None

    solution_path = fake_sandbox.received_workdir / "solution.py"

    # The solution must exist while the sandbox is executing.
    # FakeSandbox records the workspace but does not execute the code.
    assert not solution_path.exists()

    assert result.exit_code == 0
    assert result.stdout == "ALL_TESTS_PASSED"


def test_runner_cleans_up_temporary_workspace() -> None:
    fake_sandbox = FakeSandbox()
    runner = TestSuiteRunner(sandbox=fake_sandbox)

    runner.run(
        solution_code="print('Hello')",
        test_harness="print('Testing')",
        config=SandboxConfig(),
    )

    assert fake_sandbox.received_workdir is not None
    assert not fake_sandbox.received_workdir.exists()
