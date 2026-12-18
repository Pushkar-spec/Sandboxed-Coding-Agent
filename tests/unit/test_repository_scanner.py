from pathlib import Path

import pytest

from codeagent.application.repository_discovery.scanner import (
    RepositoryScanner,
)


def test_scanner_discovers_nested_files_and_directories(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    scanner = RepositoryScanner()
    result = scanner.scan(tmp_path)

    assert Path("src") in result
    assert Path("src/main.py") in result


def test_scanner_ignores_configured_directories(
    tmp_path: Path,
) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "node_modules").mkdir()

    (tmp_path / "src" / "main.py").touch()
    (tmp_path / "node_modules" / "dependency.js").touch()

    scanner = RepositoryScanner()
    result = scanner.scan(tmp_path)

    assert Path("src/main.py") in result
    assert not any("node_modules" in path.parts for path in result)


def test_scanner_raises_when_repository_does_not_exist(
    tmp_path: Path,
) -> None:
    scanner = RepositoryScanner()
    missing_path = tmp_path / "missing"

    with pytest.raises(FileNotFoundError):
        scanner.scan(missing_path)


def test_scanner_raises_when_path_is_a_file(
    tmp_path: Path,
) -> None:
    file_path = tmp_path / "main.py"
    file_path.touch()

    scanner = RepositoryScanner()

    with pytest.raises(NotADirectoryError):
        scanner.scan(file_path)
