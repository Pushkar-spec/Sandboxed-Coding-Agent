from pathlib import Path

import pytest

from codeagent.application.repository_discovery.models import RepositoryLimitError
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


def test_scanner_enforces_file_count_limit_error_and_truncate(tmp_path: Path) -> None:
    for idx in range(5):
        (tmp_path / f"file_{idx}.py").write_text("pass", encoding="utf-8")

    error_scanner = RepositoryScanner(max_scanned_files=3, limit_policy="error")
    with pytest.raises(RepositoryLimitError, match="maximum file count"):
        error_scanner.scan(tmp_path)

    truncate_scanner = RepositoryScanner(max_scanned_files=3, limit_policy="truncate")
    result = truncate_scanner.scan(tmp_path)
    assert len(result) == 3
    assert truncate_scanner.last_truncated is True
    assert truncate_scanner.last_warnings


def test_scanner_ignores_generated_dirs_but_keeps_source_dirs(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "dist").mkdir()
    (tmp_path / "build").mkdir()
    (tmp_path / ".mypy_cache").mkdir()

    (tmp_path / "src" / "main.py").touch()
    (tmp_path / "app" / "routes.py").touch()
    (tmp_path / "dist" / "bundle.js").touch()
    (tmp_path / "build" / "out.o").touch()
    (tmp_path / ".mypy_cache" / "cache.json").touch()

    scanner = RepositoryScanner()
    result = scanner.scan(tmp_path)

    assert Path("src/main.py") in result
    assert Path("app/routes.py") in result
    assert not any(part in {"dist", "build", ".mypy_cache"} for p in result for part in p.parts)
    assert result == sorted(result)
