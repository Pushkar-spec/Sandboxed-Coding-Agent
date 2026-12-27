import ast
import json
from pathlib import Path

from codeagent.application.execution.resource_policy import ResourcePolicy
from codeagent.application.execution.workspace_manager import (
    ExecutionWorkspaceManager,
    WorkspaceSecurityError,
)
from codeagent.domain.model import SandboxConfig, SandboxResult, TestExecutionResult
from codeagent.domain.ports import Sandbox

TRUSTED_REPORT_FILENAME = ".codeagent_test_outcomes.json"
MAX_REPORT_FILE_BYTES = 1_000_000


def _extract_expected_test_names(test_harness: str) -> tuple[str, ...]:
    """Extract expected test function names statically on the host."""

    try:
        tree = ast.parse(test_harness)
    except SyntaxError:
        return ()

    names: list[str] = []
    seen: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
            and node.name not in seen
        ):
            seen.add(node.name)
            names.append(node.name)

    return tuple(names)


def _build_trusted_runner_script(outcomes_filename: str) -> str:
    """Build the read-only runner that executes pytest in a child process and emits raw cases."""

    return f"""import json
import os
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

OUTCOMES_PATH = Path("/workspace") / {outcomes_filename!r}
XML_PATH = Path("/tmp") / f"pytest_results_{{uuid.uuid4().hex}}.xml"

if OUTCOMES_PATH.exists() or OUTCOMES_PATH.is_symlink():
    OUTCOMES_PATH.unlink()

child_env = {{
    "PATH": os.environ.get("PATH", ""),
    "PYTHONPATH": "/sandbox_ro",
    "PYTHONDONTWRITEBYTECODE": "1",
    "HOME": "/tmp",
}}

proc = subprocess.run(
    [
        sys.executable,
        "-m",
        "pytest",
        "/sandbox_ro/test_solution.py",
        f"--junitxml={{XML_PATH}}",
        "-q",
        "--no-header",
        "--tb=short",
    ],
    cwd="/workspace",
    env=child_env,
    capture_output=True,
    text=True,
    close_fds=True,
)

if proc.stdout:
    sys.stdout.write(proc.stdout)
if proc.stderr:
    sys.stderr.write(proc.stderr)

tampered = OUTCOMES_PATH.exists() or OUTCOMES_PATH.is_symlink()
runner_error = None
cases = []

if XML_PATH.is_symlink() or not XML_PATH.exists():
    runner_error = "Test runner produced no XML results."
else:
    try:
        tree = ET.parse(XML_PATH)
        root = tree.getroot()
        for tc in root.iter("testcase"):
            name = tc.attrib.get("name", "")
            failure = tc.find("failure")
            error = tc.find("error")
            skipped = tc.find("skipped")
            if failure is not None:
                msg = failure.attrib.get("message") or (failure.text or "Test failed.")
                cases.append({{"name": name, "outcome": "failed", "message": msg}})
            elif error is not None:
                msg = error.attrib.get("message") or (error.text or "Test error.")
                cases.append({{"name": name, "outcome": "failed", "message": msg}})
            elif skipped is not None:
                msg = skipped.attrib.get("message") or (skipped.text or "Test skipped.")
                cases.append({{"name": name, "outcome": "skipped", "message": msg}})
            else:
                cases.append({{"name": name, "outcome": "passed", "message": ""}})
    except ET.ParseError as exc:
        runner_error = f"Malformed XML results: {{exc}}"

payload = {{
    "format": "pytest_outcomes_v1",
    "tampered": tampered,
    "pytest_exit_code": proc.returncode,
    "runner_error": runner_error,
    "cases": cases,
}}

OUTCOMES_PATH.write_text(json.dumps(payload), encoding="utf-8")
sys.exit(0 if (not tampered and runner_error is None and proc.returncode == 0) else 1)
"""


class TestSuiteRunner:
    __test__ = False
    """Execute a test harness against generated code via a read-only runner in Docker."""

    REPORT_FILENAME = TRUSTED_REPORT_FILENAME

    def __init__(
        self,
        sandbox: Sandbox,
        workspace_manager: ExecutionWorkspaceManager | None = None,
        resource_policy: ResourcePolicy | None = None,
    ) -> None:
        self.sandbox = sandbox
        self.workspace_manager = (
            workspace_manager if workspace_manager is not None else ExecutionWorkspaceManager()
        )
        self.resource_policy = resource_policy if resource_policy is not None else ResourcePolicy()

    def run(
        self,
        solution_code: str,
        test_harness: str,
        config: SandboxConfig,
    ) -> TestExecutionResult:
        validated_config = self.resource_policy.validate(config)
        expected_tests = _extract_expected_test_names(test_harness)
        runner_script = _build_trusted_runner_script(outcomes_filename=self.REPORT_FILENAME)

        with self.workspace_manager.isolated_workspace() as workspace:
            sandbox_result = self.sandbox.run(
                code=runner_script,
                workdir=workspace.path,
                config=validated_config,
                read_only_files={
                    "solution.py": solution_code,
                    "test_solution.py": test_harness,
                },
            )

            raw_report, duplicate_reports, report_error = self._read_raw_outcomes(
                workspace_path=workspace.path,
            )

            try:
                validated_artifacts = self.workspace_manager.validate_artifacts(
                    workspace=workspace,
                    sandbox_result=sandbox_result,
                    exclude_paths=frozenset({self.REPORT_FILENAME}),
                )
            except WorkspaceSecurityError as exc:
                validated_artifacts = {}
                report_error = report_error or str(exc)

            cleaned_result = SandboxResult(
                stdout=sandbox_result.stdout,
                stderr=sandbox_result.stderr,
                exit_code=sandbox_result.exit_code,
                duration_s=sandbox_result.duration_s,
                timed_out=sandbox_result.timed_out,
                artifacts=validated_artifacts,
                oom_killed=sandbox_result.oom_killed,
            )

            return TestExecutionResult(
                sandbox_result=cleaned_result,
                generated_tests=test_harness,
                raw_report=raw_report,
                expected_tests=expected_tests,
                duplicate_reports=duplicate_reports,
                report_error=report_error,
            )

    def _read_raw_outcomes(
        self,
        workspace_path: Path,
    ) -> tuple[str | None, bool, str | None]:
        """Read raw test outcomes emitted by the runner without trusting container verdicts."""

        report_path = workspace_path / self.REPORT_FILENAME

        if report_path.is_symlink():
            return None, False, "Trusted test outcomes path cannot be a symlink."

        if not report_path.exists():
            return None, False, None

        try:
            resolved = report_path.resolve(strict=True)
        except OSError as exc:
            return None, False, f"Failed to resolve trusted test outcomes: {exc}"

        if not resolved.is_relative_to(workspace_path) or not resolved.is_file():
            return None, False, "Trusted test outcomes path is invalid."

        if resolved.stat().st_size > MAX_REPORT_FILE_BYTES:
            return None, False, "Trusted test outcomes exceed maximum allowed size."

        raw_text = resolved.read_text(encoding="utf-8", errors="replace").strip()
        if not raw_text:
            return None, False, "Trusted test outcomes file is empty."

        try:
            decoder = json.JSONDecoder()
            payload, end_idx = decoder.raw_decode(raw_text)
        except json.JSONDecodeError:
            return None, False, "Invalid trusted test outcomes JSON."

        if raw_text[end_idx:].strip():
            return None, True, "Duplicate test reports detected in outcomes file."

        if not isinstance(payload, dict):
            return None, False, "Invalid trusted test outcomes payload."

        if payload.get("tampered") is True:
            return None, True, "Untrusted code attempted to write to the test outcomes channel."

        return json.dumps(payload), False, None
