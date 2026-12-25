from pathlib import Path
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from codeagent import app
from codeagent.domain.model import RunStatus

runner = CliRunner()


def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "sandboxed ai coding agent" in result.stdout.lower()


def test_cli_run_invokes_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_agent = Mock()
    fake_agent.run.return_value = Mock(
        status=RunStatus.SUCCEEDED,
        attempts=(Mock(),),
        error_message=None,
    )

    monkeypatch.setattr(
        "codeagent.create_coding_agent",
        lambda settings: fake_agent,
    )

    result = runner.invoke(
        app,
        [
            "run",
            "--task",
            "Add input validation",
            "--repository",
            ".",
        ],
    )

    assert result.exit_code == 0
    fake_agent.run.assert_called_once()

    call_kwargs = fake_agent.run.call_args.kwargs
    assert call_kwargs["task"] == "Add input validation"
    assert isinstance(call_kwargs["repository_root"], Path)


def test_cli_returns_error_when_agent_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_agent = Mock()
    fake_agent.run.return_value = Mock(
        status=RunStatus.FAILED,
        attempts=(Mock(),),
        error_message="Execution failed",
    )

    monkeypatch.setattr(
        "codeagent.create_coding_agent",
        lambda settings: fake_agent,
    )

    result = runner.invoke(
        app,
        [
            "run",
            "--task",
            "Fix authentication",
            "--repository",
            ".",
        ],
    )

    assert result.exit_code == 1
    assert "Execution failed" in result.stdout
