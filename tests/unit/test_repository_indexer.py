from pathlib import Path

import pytest

from codeagent.application.repository_discovery.indexer import (
    RepositoryIndexBuilder,
)
from codeagent.application.repository_discovery.models import RepositoryLimitError


def test_indexer_builds_metadata_for_files(tmp_path: Path) -> None:
    source_file = tmp_path / "src" / "main.py"
    source_file.parent.mkdir()
    source_file.write_text("print('hello')", encoding="utf-8")

    readme = tmp_path / "README.md"
    readme.write_text("# Project", encoding="utf-8")

    builder = RepositoryIndexBuilder()

    index = builder.build(
        tmp_path,
        [
            Path("src"),
            Path("src/main.py"),
            Path("README.md"),
        ],
    )

    assert index.root == tmp_path.resolve()
    assert len(index.files) == 2

    main_file = next(file for file in index.files if file.path == Path("src/main.py"))

    assert main_file.extension == ".py"
    assert main_file.size_bytes == len(b"print('hello')")


def test_indexer_handles_empty_paths(tmp_path: Path) -> None:
    builder = RepositoryIndexBuilder()

    index = builder.build(tmp_path, [])

    assert index.root == tmp_path.resolve()
    assert index.files == ()


def test_indexer_skips_nonexistent_paths(tmp_path: Path) -> None:
    builder = RepositoryIndexBuilder()

    index = builder.build(
        tmp_path,
        [Path("missing.py")],
    )

    assert index.files == ()


def test_indexer_normalizes_file_extensions(tmp_path: Path) -> None:
    source_file = tmp_path / "main.PY"
    source_file.write_text("print('hello')")

    builder = RepositoryIndexBuilder()

    index = builder.build(tmp_path, [Path("main.PY")])

    assert index.files[0].extension == ".py"


def test_indexer_enforces_individual_and_aggregate_size_limits(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a" * 50, encoding="utf-8")
    (tmp_path / "b.py").write_text("b" * 50, encoding="utf-8")
    (tmp_path / "big.py").write_text("x" * 200, encoding="utf-8")

    # Individual limit
    strict_builder = RepositoryIndexBuilder(max_file_size_bytes=100, limit_policy="error")
    with pytest.raises(RepositoryLimitError, match="maximum indexed file size"):
        strict_builder.build(tmp_path, [Path("a.py"), Path("big.py")])

    # Aggregate limit in error mode
    agg_strict = RepositoryIndexBuilder(
        max_file_size_bytes=100,
        max_total_indexed_bytes=80,
        limit_policy="error",
    )
    with pytest.raises(RepositoryLimitError, match="Aggregate indexed size"):
        agg_strict.build(tmp_path, [Path("a.py"), Path("b.py")])

    # Truncate mode reports warnings explicitly
    trunc_builder = RepositoryIndexBuilder(
        max_file_size_bytes=100,
        max_total_indexed_bytes=80,
        limit_policy="truncate",
    )
    index = trunc_builder.build(tmp_path, [Path("a.py"), Path("b.py"), Path("big.py")])
    assert index.truncated is True
    assert index.warnings
    assert [f.path for f in index.files] == [Path("a.py")]
