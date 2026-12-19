from pathlib import Path

import pytest

from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)


def test_reader_reads_file_content(tmp_path: Path) -> None:
    source_file = tmp_path / "auth.py"
    source_file.write_text("def login(): pass", encoding="utf-8")

    reader = FileContentReader()
    result = reader.read(tmp_path, (Path("auth.py"),))

    assert len(result.files) == 1
    assert result.files[0].content == "def login(): pass"
    assert result.files[0].size_bytes == source_file.stat().st_size
    assert result.failures == ()


def test_reader_records_missing_file_and_continues(
    tmp_path: Path,
) -> None:
    valid_file = tmp_path / "auth.py"
    valid_file.write_text("def login(): pass", encoding="utf-8")

    reader = FileContentReader()

    result = reader.read(
        tmp_path,
        (Path("missing.py"), Path("auth.py")),
    )

    assert len(result.files) == 1
    assert result.files[0].path == Path("auth.py")

    assert len(result.failures) == 1
    assert result.failures[0].path == Path("missing.py")


def test_reader_handles_invalid_utf8(tmp_path: Path) -> None:
    invalid_file = tmp_path / "invalid.py"
    invalid_file.write_bytes(b"\xff\xfe\xfa")

    reader = FileContentReader()
    result = reader.read(tmp_path, (Path("invalid.py"),))

    assert result.files == ()
    assert len(result.failures) == 1
    assert "codec" in result.failures[0].reason.lower()


def test_reader_handles_empty_paths(tmp_path: Path) -> None:
    reader = FileContentReader()
    result = reader.read(tmp_path, ())

    assert result.files == ()
    assert result.failures == ()


def test_reader_rejects_path_traversal(tmp_path: Path) -> None:
    outside_file = tmp_path.parent / "outside_secret.txt"
    outside_file.write_text("secret data", encoding="utf-8")

    reader = FileContentReader()

    result = reader.read(
        tmp_path,
        (Path("../outside_secret.txt"),),
    )

    assert result.files == ()
    assert len(result.failures) == 1
    assert "escapes" in result.failures[0].reason.lower()


def test_reader_rejects_absolute_paths(tmp_path: Path) -> None:
    outside_file = tmp_path.parent / "outside.txt"
    outside_file.write_text("secret", encoding="utf-8")

    reader = FileContentReader()

    result = reader.read(
        tmp_path,
        (outside_file.resolve(),),
    )

    assert result.files == ()
    assert len(result.failures) == 1
    assert "absolute" in result.failures[0].reason.lower()


def test_reader_rejects_symlink_outside_repository(
    tmp_path: Path,
) -> None:
    outside_file = tmp_path.parent / "outside.txt"
    outside_file.write_text("secret data", encoding="utf-8")

    symlink = tmp_path / "secret_link"

    try:
        symlink.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not supported")

    reader = FileContentReader()

    result = reader.read(
        tmp_path,
        (Path("secret_link"),),
    )

    assert result.files == ()
    assert len(result.failures) == 1
    assert "escapes" in result.failures[0].reason.lower()
