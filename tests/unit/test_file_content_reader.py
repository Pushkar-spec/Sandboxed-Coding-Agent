from pathlib import Path

import pytest

from codeagent.application.repository_discovery.content_reader import (
    FileContentReader,
)
from codeagent.application.repository_discovery.models import RepositoryLimitError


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


def test_reader_rejects_oversized_file(tmp_path: Path) -> None:
    file_path = tmp_path / "large.txt"
    file_path.write_text("x" * 1_000_001, encoding="utf-8")

    reader = FileContentReader()

    result = reader.read(tmp_path, (Path("large.txt"),))

    assert result.files == ()
    assert len(result.failures) == 1
    assert "size" in result.failures[0].reason.lower()


def test_reader_rejects_binary_file(tmp_path: Path) -> None:
    file_path = tmp_path / "image.bin"
    file_path.write_bytes(b"\x00\x01\x02\x03")

    reader = FileContentReader()

    result = reader.read(tmp_path, (Path("image.bin"),))

    assert result.files == ()
    assert len(result.failures) == 1
    assert "binary" in result.failures[0].reason.lower()


def test_reader_accepts_valid_text_file(tmp_path: Path) -> None:
    file_path = tmp_path / "hello.py"
    file_path.write_text("print('Hello World')", encoding="utf-8")

    reader = FileContentReader()

    result = reader.read(tmp_path, (Path("hello.py"),))

    assert len(result.files) == 1
    assert result.files[0].content == "print('Hello World')"


def test_reader_enforces_read_count_and_aggregate_content_limits(tmp_path: Path) -> None:
    (tmp_path / "f1.py").write_text("a" * 60, encoding="utf-8")
    (tmp_path / "f2.py").write_text("b" * 60, encoding="utf-8")
    (tmp_path / "f3.py").write_text("c" * 60, encoding="utf-8")

    # Read count limit in error mode
    strict_count = FileContentReader(max_files_to_read=2, limit_policy="error")
    with pytest.raises(RepositoryLimitError, match="maximum read limit"):
        strict_count.read(tmp_path, (Path("f1.py"), Path("f2.py"), Path("f3.py")))

    # Aggregate content limit in error mode
    strict_bytes = FileContentReader(max_total_content_bytes=100, limit_policy="error")
    with pytest.raises(RepositoryLimitError, match="Aggregate read content size"):
        strict_bytes.read(tmp_path, (Path("f1.py"), Path("f2.py")))

    # Truncate mode reports skipped files and warnings
    trunc_reader = FileContentReader(
        max_files_to_read=2,
        max_total_content_bytes=100,
        limit_policy="truncate",
    )
    result = trunc_reader.read(tmp_path, (Path("f1.py"), Path("f2.py"), Path("f3.py")))
    assert result.truncated is True
    assert result.warnings
    assert [f.path for f in result.files] == [Path("f1.py")]
    assert len(result.failures) == 2
