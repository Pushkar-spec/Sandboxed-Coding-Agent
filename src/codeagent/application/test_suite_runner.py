
import tempfile
from pathlib import Path

from codeagent.domain.model import SandboxConfig, SandboxResult
from codeagent.domain.ports import Sandbox


class TestSuiteRunner:
    __test__ = False
    """Execute a trusted test harness against generated code in Docker."""

    def __init__(self, sandbox: Sandbox) -> None:
        self.sandbox = sandbox

    def run(
        self,
        solution_code: str,
        test_harness: str,
        config: SandboxConfig,
    ) -> SandboxResult:
    # Creates a temporary directory for this particular test run.
        with tempfile.TemporaryDirectory( 
            prefix="codeagent-tests-"
        ) as temp_dir:
            workdir = Path(temp_dir)

            solution_path = workdir / "solution.py"
            solution_path.write_text(
                solution_code,
                encoding="utf-8",
            )

            return self.sandbox.run(
                code=test_harness,
                workdir=workdir,
                config=config,
            )
