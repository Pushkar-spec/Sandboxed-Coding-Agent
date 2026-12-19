from pathlib import Path

from codeagent.application.repository_discovery.indexer import (
    RepositoryIndexBuilder,
)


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
