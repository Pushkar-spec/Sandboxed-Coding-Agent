from pathlib import Path

from codeagent.application.repository_discovery.discovery import (
    RepositoryDiscovery,
)
from codeagent.application.repository_discovery.models import (
    RepositoryIndex,
)


class FakeRetriever:
    def __init__(self, paths: tuple[Path, ...]) -> None:
        self.paths = paths

    def retrieve(self, task: str, index: RepositoryIndex) -> tuple[Path, ...]:
        return self.paths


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


def test_discovery_reads_relevant_file_contents(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "def calculate():\n    return 42\n",
        encoding="utf-8",
    )

    discovery = RepositoryDiscovery(
        retriever=FakeRetriever((Path("main.py"),)),
    )

    context = discovery.discover(tmp_path, "calculate function")

    assert len(context.file_contents) == 1
    assert context.file_contents[0].path == Path("main.py")
    assert "return 42" in context.file_contents[0].content


def test_discovery_excludes_sensitive_files(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text(
        "API_KEY=secret",
        encoding="utf-8",
    )

    discovery = RepositoryDiscovery(
        retriever=FakeRetriever((Path("main.py"), Path(".env"))),
    )

    context = discovery.discover(tmp_path, "configuration")

    assert Path("main.py") in context.relevant_files
    assert Path(".env") in context.relevant_files

    assert all(file.path != Path(".env") for file in context.file_contents)

    assert any(
        failure.path == Path(".env") and "sensitive" in failure.reason.lower()
        for failure in context.read_failures
    )
