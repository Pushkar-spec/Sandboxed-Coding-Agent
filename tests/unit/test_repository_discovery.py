from pathlib import Path

from codeagent.application.repository_discovery.discovery import (
    RepositoryDiscovery,
)


def test_discovery_builds_repository_context(tmp_path: Path) -> None:
    source_file = tmp_path / "src" / "authentication.py"
    source_file.parent.mkdir()
    source_file.write_text("def authenticate(): pass", encoding="utf-8")

    database_file = tmp_path / "src" / "database.py"
    database_file.write_text("def connect(): pass", encoding="utf-8")

    retriever = RepositoryDiscovery()

    context = retriever.discover(
        root=tmp_path,
        task="Fix authentication bug",
    )

    assert context.root == tmp_path.resolve()
    assert context.task == "Fix authentication bug"
    assert Path("src/authentication.py") in context.relevant_files
    assert Path("src/database.py") not in context.relevant_files


def test_discovery_handles_empty_repository(tmp_path: Path) -> None:
    discovery = RepositoryDiscovery()

    context = discovery.discover(
        root=tmp_path,
        task="Fix authentication bug",
    )

    assert context.root == tmp_path.resolve()
    assert context.relevant_files == ()


def test_discovery_raises_for_nonexistent_repository() -> None:
    discovery = RepositoryDiscovery()

    missing_root = Path("nonexistent_repository_for_test")

    try:
        discovery.discover(
            root=missing_root,
            task="Fix authentication bug",
        )
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Expected FileNotFoundError")
