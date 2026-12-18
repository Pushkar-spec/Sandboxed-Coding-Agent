from pathlib import Path

from codeagent.application.repository_discovery.models import (
    RepositoryContext,
)


def test_repository_context_stores_information() -> None:
    context = RepositoryContext(
        root=Path("/project"),
        task="Fix authentication bug",
        relevant_files=(
            Path("src/authentication.py"),
            Path("tests/test_login.py"),
        ),
    )

    assert context.root == Path("/project")
    assert context.task == "Fix authentication bug"
    assert len(context.relevant_files) == 2


def test_repository_context_can_have_no_relevant_files() -> None:
    context = RepositoryContext(
        root=Path("/project"),
        task="Fix authentication bug",
    )

    assert context.relevant_files == ()


def test_repository_context_preserves_relative_paths() -> None:
    context = RepositoryContext(
        root=Path("/project"),
        task="Fix login",
        relevant_files=(Path("src/login.py"),),
    )

    assert not context.relevant_files[0].is_absolute()
    assert context.relevant_files[0] == Path("src/login.py")
