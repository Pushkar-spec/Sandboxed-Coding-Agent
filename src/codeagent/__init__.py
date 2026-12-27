import os
from pathlib import Path
from typing import Annotated

import typer

from codeagent.bootstrap import create_coding_agent
from codeagent.config import Settings
from codeagent.domain.model import (
    AttemptRecord,
    ExecutionStepResult,
    ExecutionStepType,
    RunStatus,
)

app = typer.Typer(
    name="codeagent",
    help="A sandboxed AI coding agent.",
)

_ATTEMPT_DIVIDER = "=" * 50
_SECRET_ENV_NAMES = frozenset(
    {
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "LANGSMITH_API_KEY",
        "LANGCHAIN_API_KEY",
    }
)
_SECRET_ENV_SUFFIXES = ("_API_KEY", "_SECRET", "_TOKEN", "_PASSWORD")
_MAX_RUNTIME_OUTPUT_CHARS = 2000


@app.callback()
def app_callback() -> None:
    """A sandboxed AI coding agent."""


def _redact_secrets(text: str) -> str:
    """Redact known environment secret values from displayed text."""

    redacted = text
    for key, value in os.environ.items():
        if not value or len(value) < 6:
            continue
        if key in _SECRET_ENV_NAMES or key.endswith(_SECRET_ENV_SUFFIXES):
            redacted = redacted.replace(value, "[REDACTED]")
    return redacted


def _find_step(
    attempt: AttemptRecord,
    step_type: ExecutionStepType,
) -> ExecutionStepResult | None:
    for step in attempt.step_results:
        if step.step_type == step_type:
            return step
    return None


def _echo_bounded_output(label: str, text: str) -> None:
    stripped = text.strip()
    if not stripped:
        return
    sanitized = _redact_secrets(stripped)
    if len(sanitized) > _MAX_RUNTIME_OUTPUT_CHARS:
        sanitized = f"{sanitized[:_MAX_RUNTIME_OUTPUT_CHARS]}\n    ... [truncated]"
    typer.echo(label)
    typer.echo(f"    {sanitized}")


def _echo_attempt_diagnostics(attempt: AttemptRecord) -> None:
    """Print complete per-attempt artifacts and diagnostics safely."""

    typer.echo(f"\n{_ATTEMPT_DIVIDER}")
    typer.echo(f"ATTEMPT {attempt.attempt_number}")
    typer.echo(_ATTEMPT_DIVIDER)

    generate_step = _find_step(attempt, ExecutionStepType.GENERATE)
    execute_step = _find_step(attempt, ExecutionStepType.EXECUTE)
    test_step = _find_step(attempt, ExecutionStepType.TEST)

    typer.echo("\nGENERATED SOLUTION:")
    if attempt.generated_code and attempt.generated_code.strip():
        if attempt.solution_target_files:
            typer.echo(f"File: {', '.join(attempt.solution_target_files)}")
        typer.echo("\n```python")
        typer.echo(_redact_secrets(attempt.generated_code.rstrip("\n")))
        typer.echo("```")
    else:
        reason = (
            generate_step.error_message
            if generate_step is not None and generate_step.error_message
            else attempt.failure_message
        )
        if reason:
            typer.echo(f"Not generated ({_redact_secrets(reason)})")
        else:
            typer.echo("Not generated")

    typer.echo("\nGENERATED TESTS:")
    if attempt.generated_tests and attempt.generated_tests.strip():
        typer.echo("\n```python")
        typer.echo(_redact_secrets(attempt.generated_tests.rstrip("\n")))
        typer.echo("```")
    else:
        test_gen_reason = (
            test_step.error_message if test_step is not None and test_step.error_message else None
        )
        if test_gen_reason:
            typer.echo(f"Not generated ({_redact_secrets(test_gen_reason)})")
        else:
            typer.echo("Not generated")

    typer.echo("\nEXECUTION:")
    if execute_step is not None:
        typer.echo(f"Status: {execute_step.status.value.upper()}")
    elif attempt.sandbox_result is not None:
        exec_ok = (
            attempt.sandbox_result.exit_code == 0
            and not attempt.sandbox_result.timed_out
            and not attempt.sandbox_result.oom_killed
        )
        typer.echo(f"Status: {'SUCCEEDED' if exec_ok else 'FAILED'}")
    else:
        typer.echo("Status: NOT RUN")

    if attempt.sandbox_result is not None:
        _echo_bounded_output("Stdout:", attempt.sandbox_result.stdout)
        _echo_bounded_output("Stderr:", attempt.sandbox_result.stderr)

    typer.echo("\nTEST RESULTS:")
    if attempt.test_report is not None:
        typer.echo(f"Passed: {attempt.test_report.passed_tests}")
        typer.echo(f"Failed: {attempt.test_report.failed_tests}")
        if attempt.test_report.failures:
            typer.echo("Failures:")
            for failure in attempt.test_report.failures:
                typer.echo(f"  - {failure.test}: {_redact_secrets(failure.message)}")
    elif test_step is not None:
        typer.echo(f"Status: {test_step.status.value.upper()}")
        if test_step.error_message:
            typer.echo(f"Reason: {_redact_secrets(test_step.error_message)}")
    else:
        typer.echo("Not run")
    typer.echo("\nTEST RESULTS:")
    if attempt.test_report is not None:
        typer.echo(f"Passed: {attempt.test_report.passed_tests}")
        typer.echo(f"Failed: {attempt.test_report.failed_tests}")
        if attempt.test_report.failures:
            typer.echo("Failures:")
            for failure in attempt.test_report.failures:
                typer.echo(
                    f"  - {failure.test}: {_redact_secrets(failure.message)}"
                )
    elif test_step is not None:
        typer.echo(f"Status: {test_step.status.value.upper()}")
        if test_step.error_message:
            typer.echo(f"Reason: {_redact_secrets(test_step.error_message)}")
    else:
        typer.echo("Not run")

    typer.echo("\nEVALUATION:")
    if attempt.evaluation_status is not None:
        typer.echo(f"Status: {attempt.evaluation_status.value.upper()}")
    elif attempt.evaluation is not None:
        eval_label = "PASSED" if attempt.evaluation.passed else "FAILED"
        typer.echo(f"Status: {eval_label}")
    else:
        typer.echo("Status: NOT_PERFORMED")

    if attempt.evaluation is not None and attempt.evaluation.failed_criteria:
        typer.echo("Failed criteria:")
        for criterion in attempt.evaluation.failed_criteria:
            typer.echo(f"  - {_redact_secrets(criterion)}")

    if attempt.failure_kind is not None:
        typer.echo(f"\nFailure category: {attempt.failure_kind.value.upper()}")

    if attempt.failure_message:
        typer.echo(f"Failure reason: {_redact_secrets(attempt.failure_message)}")

    typer.echo(f"\n{_ATTEMPT_DIVIDER}")


@app.command()
def run(
    task: Annotated[
        str,
        typer.Option(
            "--task",
            help="Coding task for the agent.",
        ),
    ],
    repository: Annotated[
        Path,
        typer.Option(
            "--repository",
            help="Path to the target repository.",
            exists=True,
            file_okay=False,
            dir_okay=True,
            resolve_path=True,
        ),
    ] = Path("."),
) -> None:
    """Run the coding agent on a repository."""

    settings = Settings()
    agent = create_coding_agent(settings)

    typer.echo(f"Task: {task}")
    typer.echo(f"Repository: {repository}")
    typer.echo("Starting coding agent...")

    displayed_attempts: set[int] = set()

    def handle_attempt_complete(attempt: AttemptRecord) -> None:
        displayed_attempts.add(attempt.attempt_number)
        _echo_attempt_diagnostics(attempt)

    result = agent.run(
        task=task,
        repository_root=repository,
        on_attempt_complete=handle_attempt_complete,
    )

    for attempt in result.attempts:
        if isinstance(attempt, AttemptRecord) and attempt.attempt_number not in displayed_attempts:
            _echo_attempt_diagnostics(attempt)

    for attempt in result.attempts:
        if (
            isinstance(attempt, AttemptRecord)
            and attempt.attempt_number not in displayed_attempts
        ):
            _echo_attempt_diagnostics(attempt)

    typer.echo(f"\nStatus: {result.status.value.upper()}")
    typer.echo(f"Attempts: {len(result.attempts)}")

    if result.error_message:
        typer.echo(f"\nError: {_redact_secrets(result.error_message)}")

    if result.status == RunStatus.FAILED:
        raise typer.Exit(code=1)

    typer.echo("\nTask completed successfully.")


def main() -> None:
    """CLI entry point."""
    app()
