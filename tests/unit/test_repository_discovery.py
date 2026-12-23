from pathlib import Path

import pytest

from codeagent.application.repository_discovery.discovery import (
    RepositoryDiscovery,
)
from codeagent.application.repository_discovery.models import (
    DiscoveryLimits,
    RepositoryIndex,
    RepositoryLimitError,
)
from codeagent.config import Settings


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

    assert Path(".env") in context.discovered_files
    assert Path("main.py") in context.relevant_files
    assert Path("main.py") in context.readable_files
    assert Path("main.py") in context.modifiable_files

    assert Path(".env") not in context.relevant_files
    assert Path(".env") not in context.readable_files
    assert Path(".env") not in context.modifiable_files

    assert all(file.path != Path(".env") for file in context.file_contents)

    assert any(
        failure.path == Path(".env") and "sensitive" in failure.reason.lower()
        for failure in context.read_failures
    )


def test_discovery_separates_discovered_readable_and_modifiable_files(
    tmp_path: Path,
) -> None:
    (tmp_path / "main.py").write_text("print('hello')", encoding="utf-8")
    (tmp_path / "other.py").write_text("print('other')", encoding="utf-8")
    (tmp_path / "binary.bin").write_bytes(b"\x00\x01\x02")

    discovery = RepositoryDiscovery(
        retriever=FakeRetriever((Path("main.py"), Path("binary.bin"))),
    )

    context = discovery.discover(tmp_path, "main")

    assert set(context.discovered_files) == {
        Path("main.py"),
        Path("other.py"),
        Path("binary.bin"),
    }
    assert context.readable_files == (Path("main.py"), Path("binary.bin"))
    assert context.modifiable_files == (Path("main.py"),)
    assert [file.path for file in context.file_contents] == [Path("main.py")]


def test_discovery_reports_truncation_warnings_and_respects_settings_limits(
    tmp_path: Path,
) -> None:
    for idx in range(4):
        (tmp_path / f"auth_{idx}.py").write_text("def auth(): pass\n", encoding="utf-8")

    strict_discovery = RepositoryDiscovery(
        limits=DiscoveryLimits(max_scanned_files=2, limit_policy="error"),
    )
    with pytest.raises(RepositoryLimitError):
        strict_discovery.discover(tmp_path, "auth")

    truncating_discovery = RepositoryDiscovery(
        limits=DiscoveryLimits(
            max_scanned_files=2,
            max_selected_files=2,
            limit_policy="truncate",
        ),
    )
    context = truncating_discovery.discover(tmp_path, "auth")
    assert context.truncated is True
    assert context.warnings

    default_limits = Settings().discovery_limits()
    assert default_limits.max_scanned_files == 5_000
    assert default_limits.max_total_content_bytes == 500_000
