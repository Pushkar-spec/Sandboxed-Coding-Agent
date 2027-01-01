from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

TASK_ID = "err003"
TARGET_FILENAME = "workspace_provisioner.py"
HIDDEN_TESTS_FILENAME = "hidden_tests.py"
DEFAULT_TIMEOUT_SECONDS = 30


def _build_result(
    *,
    status: str,
    exit_code: int,
    duration_seconds: float,
    stdout: str = "",
    stderr: str = "",
) -> dict[str, Any]:
    return {
        "task_id": TASK_ID,
        "status": status,
        "exit_code": exit_code,
        "duration_seconds": round(duration_seconds, 4),
        "stdout": stdout,
        "stderr": stderr,
    }


def _validate_workspace(workspace_arg: str) -> tuple[Path | None, str | None]:
    candidate_dir = Path(workspace_arg)
    if not candidate_dir.exists() or not candidate_dir.is_dir():
        return None, f"Workspace directory does not exist: '{workspace_arg}'"

    try:
        resolved_workspace = candidate_dir.resolve(strict=True)
    except OSError as exc:
        return None, f"Failed to resolve workspace directory: {exc}"

    target_path = resolved_workspace / TARGET_FILENAME
    if not target_path.exists():
        return None, f"Required file '{TARGET_FILENAME}' not found in workspace."

    if target_path.is_symlink():
        return None, f"Target file '{TARGET_FILENAME}' cannot be a symlink."

    try:
        resolved_target = target_path.resolve(strict=True)
    except OSError as exc:
        return None, f"Failed to resolve '{TARGET_FILENAME}': {exc}"

    if not resolved_target.is_relative_to(resolved_workspace):
        return None, f"Target file '{TARGET_FILENAME}' escapes workspace."

    if not resolved_target.is_file():
        return None, f"Target path '{TARGET_FILENAME}' is not a regular file."

    return resolved_workspace, None


def _parse_junit_counts(xml_path: Path) -> tuple[bool, str, int, int, int, int]:
    if not xml_path.is_file():
        return False, "JUnit XML report was not generated.", 0, 0, 0, 0
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        return False, f"Failed to parse JUnit XML report: {exc}", 0, 0, 0, 0

    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    if not suites:
        return False, "JUnit XML report contains no testsuite elements.", 0, 0, 0, 0

    try:
        tests = sum(int(s.attrib.get("tests", "0")) for s in suites)
        failures = sum(int(s.attrib.get("failures", "0")) for s in suites)
        errors = sum(int(s.attrib.get("errors", "0")) for s in suites)
        skipped = sum(int(s.attrib.get("skipped", "0")) for s in suites)
    except ValueError as exc:
        return False, f"Invalid numeric attribute in JUnit XML: {exc}", 0, 0, 0, 0

    return True, "ok", tests, failures, errors, skipped


def verify_workspace(
    workspace_arg: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[dict[str, Any], int]:
    """Run err003 hidden tests against a candidate workspace and return (report, exit_code)."""

    workspace_root, error_message = _validate_workspace(workspace_arg)
    if workspace_root is None:
        return (
            _build_result(
                status="error",
                exit_code=2,
                duration_seconds=0.0,
                stderr=error_message or "Invalid workspace.",
            ),
            2,
        )

    evaluator_dir = Path(__file__).resolve().parent
    hidden_tests_path = evaluator_dir / HIDDEN_TESTS_FILENAME
    if not hidden_tests_path.is_file():
        return (
            _build_result(
                status="error",
                exit_code=2,
                duration_seconds=0.0,
                stderr=f"Hidden test file not found: '{hidden_tests_path}'",
            ),
            2,
        )

    env = os.environ.copy()
    env["PYTHONPATH"] = str(workspace_root)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    start_time = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp_dir:
        xml_path = Path(tmp_dir) / "junit.xml"
        command = [
            sys.executable,
            "-m",
            "pytest",
            str(hidden_tests_path),
            f"--rootdir={evaluator_dir}",
            "--noconftest",
            f"--junitxml={xml_path}",
            "-q",
            "--tb=short",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ]

        try:
            completed = subprocess.run(
                command,
                cwd=tmp_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.perf_counter() - start_time
            stdout_text = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr_text = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            timeout_note = f"Hidden test execution timed out after {timeout_seconds}s."
            combined_stderr = f"{stderr_text}\n{timeout_note}".strip()
            return (
                _build_result(
                    status="error",
                    exit_code=2,
                    duration_seconds=duration,
                    stdout=stdout_text,
                    stderr=combined_stderr,
                ),
                2,
            )
        except OSError as exc:
            duration = time.perf_counter() - start_time
            return (
                _build_result(
                    status="error",
                    exit_code=2,
                    duration_seconds=duration,
                    stderr=f"Failed to launch pytest subprocess: {exc}",
                ),
                2,
            )

        xml_ok, xml_reason, tests, failures, errors, skipped = _parse_junit_counts(xml_path)

    duration = time.perf_counter() - start_time
    stderr_out = completed.stderr

    if (
        completed.returncode == 0
        and xml_ok
        and (tests - skipped) > 0
        and failures == 0
        and errors == 0
    ):
        status = "passed"
        process_exit = 0
        reported_exit = 0
    elif (
        completed.returncode == 1
        and xml_ok
        and (tests - skipped) > 0
        and errors == 0
        and failures > 0
    ):
        status = "failed"
        process_exit = 1
        reported_exit = 1
    else:
        status = "error"
        process_exit = completed.returncode if completed.returncode > 1 else 2
        reported_exit = process_exit
        if not xml_ok or (tests - skipped) == 0:
            note = xml_reason if not xml_ok else "No hidden tests were collected or executed."
            stderr_out = f"{stderr_out}\n{note}".strip()

    return (
        _build_result(
            status=status,
            exit_code=reported_exit,
            duration_seconds=duration,
            stdout=completed.stdout,
            stderr=stderr_out,
        ),
        process_exit,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Execute hidden verification tests for err003.",
    )
    parser.add_argument(
        "--workspace",
        required=True,
        help="Path to the candidate workspace containing workspace_provisioner.py.",
    )
    args = parser.parse_args(argv)

    report, process_exit = verify_workspace(args.workspace)
    print(json.dumps(report, indent=2))
    return process_exit


if __name__ == "__main__":
    raise SystemExit(main())
