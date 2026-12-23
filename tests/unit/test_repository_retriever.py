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


def test_retriever_ranks_filename_and_related_vocabulary_deterministically() -> None:
    index = RepositoryIndex(
        root=Path("/project"),
        files=(
            FileMetadata(path=Path("src/unrelated.py"), extension=".py", size_bytes=100),
            FileMetadata(path=Path("src/middleware.py"), extension=".py", size_bytes=100),
            FileMetadata(path=Path("src/routes.py"), extension=".py", size_bytes=100),
            FileMetadata(path=Path("src/user_service.py"), extension=".py", size_bytes=100),
            FileMetadata(path=Path("src/auth_handler.py"), extension=".py", size_bytes=100),
        ),
    )

    retriever = RepositoryRetriever(max_results=3)

    results_first = retriever.retrieve("Fix authentication issue", index)
    results_second = retriever.retrieve("Fix authentication issue", index)

    assert results_first == results_second
    assert len(results_first) == 3
    assert results_first[0] == "src/auth_handler.py"
    assert "src/unrelated.py" not in results_first


def test_retriever_matches_source_content_without_reading_sensitive_files(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "routes.py").write_text(
        "def verify_jwt_token(token):\n    return authenticate_user(token)\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "math_utils.py").write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("authenticate_secret=1234", encoding="utf-8")

    index = RepositoryIndex(
        root=tmp_path,
        files=(
            FileMetadata(path=Path("src/routes.py"), extension=".py", size_bytes=68),
            FileMetadata(path=Path("src/math_utils.py"), extension=".py", size_bytes=32),
            FileMetadata(path=Path(".env"), extension=".env", size_bytes=24),
        ),
    )

    retriever = RepositoryRetriever()
    results = retriever.retrieve("Debug verify_jwt_token", index)

    assert "src/routes.py" in results
    assert "src/math_utils.py" not in results


def test_retriever_falls_back_to_entrypoints_when_no_keywords_match() -> None:
    index = RepositoryIndex(
        root=Path("/project"),
        files=(
            FileMetadata(path=Path("src/helper.py"), extension=".py", size_bytes=100),
            FileMetadata(path=Path("src/main.py"), extension=".py", size_bytes=100),
            FileMetadata(path=Path("README.md"), extension=".md", size_bytes=100),
        ),
    )

    retriever = RepositoryRetriever(fallback_limit=2)
    results = retriever.retrieve("Completely unrelated request xyz", index)

    assert results == ["README.md", "src/main.py"]
