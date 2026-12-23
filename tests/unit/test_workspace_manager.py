from pathlib import Path

import pytest

from codeagent.application.execution.workspace_manager import (
    ExecutionWorkspaceManager,
    WorkspaceSecurityError,
)
from codeagent.domain.model import SandboxResult


def test_workspace_copies_only_approved_files_and_cleans_up(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "app.py").write_text("print('app')", encoding="utf-8")
    (repo / "src" / "other.py").write_text("print('other')", encoding="utf-8")
    (repo / ".env").write_text("SECRET=1234", encoding="utf-8")

    manager = ExecutionWorkspaceManager()
    captured_path: Path | None = None

    with manager.isolated_workspace(
        source_root=repo,
        approved_files=(Path("src/app.py"),),
    ) as workspace:
        captured_path = workspace.path
        assert workspace.path != repo.resolve()
        assert (workspace.path / "src" / "app.py").read_text(encoding="utf-8") == "print('app')"
        assert not (workspace.path / "src" / "other.py").exists()
        assert not (workspace.path / ".env").exists()
        assert workspace.seeded_files == frozenset({"src/app.py"})

    assert captured_path is not None
    assert not captured_path.exists()


def test_workspace_rejects_sensitive_files(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".env").write_text("SECRET=1234", encoding="utf-8")

    manager = ExecutionWorkspaceManager()

    with (
        pytest.raises(WorkspaceSecurityError, match="sensitive"),
        manager.isolated_workspace(
            source_root=repo,
            approved_files=(Path(".env"),),
        ),
    ):
        pass


def test_workspace_rejects_files_outside_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside secret", encoding="utf-8")

    manager = ExecutionWorkspaceManager()

    with (
        pytest.raises(WorkspaceSecurityError),
        manager.isolated_workspace(
            source_root=repo,
            approved_files=(Path("../outside.txt"),),
        ),
    ):
        pass


def test_workspace_rejects_symlinks_escaping_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")

    link_path = repo / "leak.txt"
    try:
        link_path.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not supported")

    manager = ExecutionWorkspaceManager()

    with (
        pytest.raises(WorkspaceSecurityError, match="Symlinks"),
        manager.isolated_workspace(
            source_root=repo,
            approved_files=(Path("leak.txt"),),
        ),
    ):
        pass


def test_workspace_cleans_up_after_exception(tmp_path: Path) -> None:
    manager = ExecutionWorkspaceManager()
    captured_path: Path | None = None

    with pytest.raises(RuntimeError, match="boom"), manager.isolated_workspace() as workspace:
        captured_path = workspace.path
        (workspace.path / "temp.txt").write_text("data", encoding="utf-8")
        raise RuntimeError("boom")

    assert captured_path is not None
    assert not captured_path.exists()


def test_validate_artifacts_rejects_unsafe_and_sensitive_outputs(tmp_path: Path) -> None:
    manager = ExecutionWorkspaceManager()

    with manager.isolated_workspace() as workspace:
        (workspace.path / "out.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        valid = manager.validate_artifacts(
            workspace=workspace,
            sandbox_result=SandboxResult(artifacts={"out.csv": 8}),
        )
        assert valid == {"out.csv": 8}

        with pytest.raises(WorkspaceSecurityError, match="Unsafe"):
            manager.validate_artifacts(
                workspace=workspace,
                sandbox_result=SandboxResult(artifacts={"../escape.txt": 10}),
            )

        with pytest.raises(WorkspaceSecurityError, match="sensitive"):
            manager.validate_artifacts(
                workspace=workspace,
                sandbox_result=SandboxResult(artifacts={".env": 10}),
            )
