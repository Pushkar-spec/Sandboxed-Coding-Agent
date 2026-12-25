from pathlib import Path
from typing import Annotated

import typer

from codeagent.bootstrap import create_coding_agent
from codeagent.config import Settings
from codeagent.domain.model import RunStatus

app = typer.Typer(
    name="codeagent",
    help="A sandboxed AI coding agent.",
)


@app.callback()
def app_callback() -> None:
    """A sandboxed AI coding agent."""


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

    result = agent.run(
        task=task,
        repository_root=repository,
    )

    typer.echo(f"\nStatus: {result.status.value}")
    typer.echo(f"Attempts: {len(result.attempts)}")

    if result.error_message:
        typer.echo(f"Error: {result.error_message}")

    if result.status == RunStatus.FAILED:
        raise typer.Exit(code=1)

    typer.echo("\nTask completed successfully.")


def main() -> None:
    """CLI entry point."""
    app()
