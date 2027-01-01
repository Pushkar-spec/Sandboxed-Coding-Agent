from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

TASK_ID = "ref003"
TARGET_FILENAME = "notification_dispatcher.py"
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


def verify_workspace(
    workspace_arg: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[dict[str, Any], int]:
    """Run ref003 hidden tests against a candidate workspace and return (report, exit_code)."""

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

    hidden_tests_path = Path(__file__).resolve().parent / HIDDEN_TESTS_FILENAME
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

    command = [
        sys.executable,
        "-m",
        "pytest",
        str(hidden_tests_path),
        "-q",
        "--tb=short",
        "--no-header",
        "-p",
        "no:cacheprovider",
    ]

    start_time = time.perf_counter()
    try:
        completed = subprocess.run(
            command,
            cwd=tempfile.gettempdir(),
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

    duration = time.perf_counter() - start_time

    if completed.returncode == 0:
        status = "passed"
        process_exit = 0
    elif completed.returncode == 1:
        status = "failed"
        process_exit = 1
    else:
        status = "error"
        process_exit = completed.returncode if completed.returncode > 0 else 2

    return (
        _build_result(
            status=status,
            exit_code=completed.returncode,
            duration_seconds=duration,
            stdout=completed.stdout,
            stderr=completed.stderr,
        ),
        process_exit,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Execute hidden verification tests for ref003.",
    )
    parser.add_argument(
        "--workspace",
        required=True,
        help="Path to the candidate workspace containing notification_dispatcher.py.",
    )
    args = parser.parse_args(argv)

    report, process_exit = verify_workspace(args.workspace)
    print(json.dumps(report, indent=2))
    return process_exit


if __name__ == "__main__":
    raise SystemExit(main())
