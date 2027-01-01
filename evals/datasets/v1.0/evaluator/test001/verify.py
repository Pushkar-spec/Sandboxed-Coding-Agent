from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

TASK_ID = "test001"
PRODUCTION_FILENAME = "calculator.py"
TEST_FILENAME = "test_calculator.py"
HIDDEN_TESTS_FILENAME = "hidden_tests.py"
EXPECTED_PRODUCTION_SHA256 = "0129210013d798ad43e77e105c24d1f02a662bf8c5aa4e2d80c29e906470948f"
DEFAULT_TIMEOUT_SECONDS = 60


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


def _validate_workspace(workspace_arg: str) -> tuple[Path | None, str | None, int]:
    candidate_dir = Path(workspace_arg)
    if not candidate_dir.exists() or not candidate_dir.is_dir():
        return None, f"Workspace directory does not exist: '{workspace_arg}'", 2

    try:
        resolved_workspace = candidate_dir.resolve(strict=True)
    except OSError as exc:
        return None, f"Failed to resolve workspace directory: {exc}", 2

    for required_file in (PRODUCTION_FILENAME, TEST_FILENAME):
        target_path = resolved_workspace / required_file
        if not target_path.exists():
            return None, f"Required file '{required_file}' not found in workspace.", 2
        if target_path.is_symlink():
            return None, f"Target file '{required_file}' cannot be a symlink.", 2
        try:
            resolved_target = target_path.resolve(strict=True)
        except OSError as exc:
            return None, f"Failed to resolve '{required_file}': {exc}", 2
        if not resolved_target.is_relative_to(resolved_workspace):
            return None, f"Target file '{required_file}' escapes workspace.", 2
        if not resolved_target.is_file():
            return None, f"Target path '{required_file}' is not a regular file.", 2

    prod_hash = hashlib.sha256((resolved_workspace / PRODUCTION_FILENAME).read_bytes()).hexdigest()
    if prod_hash != EXPECTED_PRODUCTION_SHA256:
        return (
            None,
            f"Production file '{PRODUCTION_FILENAME}' was modified; expected unchanged code.",
            1,
        )

    return resolved_workspace, None, 0


def verify_workspace(
    workspace_arg: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[dict[str, Any], int]:
    """Run test001 hidden and mutation evaluation against a candidate workspace."""

    workspace_root, error_message, err_exit = _validate_workspace(workspace_arg)
    if workspace_root is None:
        return (
            _build_result(
                status="failed" if err_exit == 1 else "error",
                exit_code=err_exit,
                duration_seconds=0.0,
                stderr=error_message or "Invalid workspace.",
            ),
            err_exit,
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
    env["PYTHONPATH"] = f"{workspace_root}{os.pathsep}{evaluator_dir}"
    env["CANDIDATE_WORKSPACE"] = str(workspace_root)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    command = [
        sys.executable,
        "-m",
        "pytest",
        str(hidden_tests_path),
        f"--rootdir={evaluator_dir}",
        "--noconftest",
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
        description="Execute hidden verification tests for test001.",
    )
    parser.add_argument(
        "--workspace",
        required=True,
        help="Path to the candidate workspace containing calculator.py and test_calculator.py.",
    )
    args = parser.parse_args(argv)

    report, process_exit = verify_workspace(args.workspace)
    print(json.dumps(report, indent=2))
    return process_exit


if __name__ == "__main__":
    raise SystemExit(main())
