from pathlib import Path

from codeagent.application.repository_discovery.models import (
    FileMetadata,
    RepositoryIndex,
)
from codeagent.application.repository_discovery.retriever import (
    RepositoryRetriever,
)


def test_retriever_selects_matching_files() -> None:
    index = RepositoryIndex(
        root=Path("/project"),
        files=(
            FileMetadata(
                path=Path("src/authentication.py"),
                extension=".py",
                size_bytes=100,
            ),
            FileMetadata(
                path=Path("src/database.py"),
                extension=".py",
                size_bytes=200,
            ),
            FileMetadata(
                path=Path("tests/test_login.py"),
                extension=".py",
                size_bytes=150,
            ),
        ),
    )

    retriever = RepositoryRetriever()

    results = retriever.retrieve("Fix authentication login", index)

    assert "src/authentication.py" in results
    assert "tests/test_login.py" in results
    assert "src/database.py" not in results


def test_retriever_returns_empty_list_when_no_match() -> None:
    index = RepositoryIndex(
        root=Path("/project"),
        files=(
            FileMetadata(
                path=Path("src/database.py"),
                extension=".py",
                size_bytes=100,
            ),
        ),
    )

    retriever = RepositoryRetriever()

    results = retriever.retrieve("Fix authentication bug", index)

    assert results == []


def test_retriever_handles_case_insensitive_matching() -> None:
    index = RepositoryIndex(
        root=Path("/project"),
        files=(
            FileMetadata(
                path=Path("src/Authentication.py"),
                extension=".py",
                size_bytes=100,
            ),
        ),
    )

    retriever = RepositoryRetriever()

    results = retriever.retrieve("fix AUTHENTICATION", index)

    assert results == ["src/Authentication.py"]


def test_retriever_handles_empty_task() -> None:
    index = RepositoryIndex(
        root=Path("/project"),
        files=(
            FileMetadata(
                path=Path("src/main.py"),
                extension=".py",
                size_bytes=100,
            ),
        ),
    )

    retriever = RepositoryRetriever()

    results = retriever.retrieve("", index)

    assert results == []
