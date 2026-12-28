from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

import pytest

from codeagent.application.repository_discovery.models import RepositoryContext
from codeagent.application.repository_file_applier import (
    FileApplicationConflictError,
    FileApplicationError,
    FileApplicationSecurityError,
    RepositoryFileApplier,
)


def _create_repo_file(root: Path, relative: str, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _make_context(
    root: Path,
    modifiable_files: tuple[Path, ...],
) -> RepositoryContext:
    return RepositoryContext(
        root=root,
        task="Update repository file",
        discovered_files=modifiable_files,
        readable_files=modifiable_files,
        modifiable_files=modifiable_files,
    )


# --- Snapshot tests ---


def test_capture_snapshot_records_exact_bytes_and_sha256(tmp_path: Path) -> None:
    target = _create_repo_file(tmp_path, "src/calculator.py", "def add(a, b):\n    return a - b\n")
    applier = RepositoryFileApplier()
    context = _make_context(tmp_path, (Path("src/calculator.py"),))

    snapshot = applier.capture_snapshot(
        tmp_path,
        "src/calculator.py",
        repository_context=context,
    )

    expected_bytes = target.read_bytes()
    assert snapshot.target_path == "src/calculator.py"
    assert snapshot.original_bytes == expected_bytes
    assert snapshot.original_sha256 == hashlib.sha256(expected_bytes).hexdigest()


def test_capture_snapshot_rejects_missing_target(tmp_path: Path) -> None:
    applier = RepositoryFileApplier()
    context = _make_context(tmp_path, (Path("src/missing.py"),))

    with pytest.raises(FileApplicationSecurityError, match="does not exist"):
        applier.capture_snapshot(tmp_path, "src/missing.py", repository_context=context)


def test_capture_snapshot_rejects_directory_target(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    applier = RepositoryFileApplier()
    context = _make_context(tmp_path, (Path("src"),))

    with pytest.raises(FileApplicationSecurityError, match="not a regular file"):
        applier.capture_snapshot(tmp_path, "src", repository_context=context)


def test_capture_snapshot_rejects_symlink_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text("print('outside')\n", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    link = repo / "link.py"
    try:
        link.symlink_to(outside)
    except OSError:
        link.write_text("print('local')\n", encoding="utf-8")
        real_is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path,
            "is_symlink",
            lambda self: True if self.name == "link.py" else real_is_symlink(self),
        )

    applier = RepositoryFileApplier()
    context = _make_context(repo, (Path("link.py"),))

    with pytest.raises(FileApplicationSecurityError, match="[Ss]ymlink"):
        applier.capture_snapshot(repo, "link.py", repository_context=context)


def test_capture_snapshot_rejects_symlink_parent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    (outside_dir / "app.py").write_text("print('outside')\n", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    linked_dir = repo / "linked_pkg"
    try:
        linked_dir.symlink_to(outside_dir, target_is_directory=True)
    except OSError:
        (repo / "linked_pkg").mkdir()
        (repo / "linked_pkg" / "app.py").write_text("print('local')\n", encoding="utf-8")
        real_is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path,
            "is_symlink",
            lambda self: True if self.name == "linked_pkg" else real_is_symlink(self),
        )

    applier = RepositoryFileApplier()
    context = _make_context(repo, (Path("linked_pkg/app.py"),))

    with pytest.raises(FileApplicationSecurityError, match="[Ss]ymlink"):
        applier.capture_snapshot(repo, "linked_pkg/app.py", repository_context=context)


@pytest.mark.parametrize(
    "unsafe_target",
    [
        "../outside.py",
        "src/../../outside.py",
        "/etc/passwd",
        "C:\\temp\\evil.py",
    ],
)
def test_capture_snapshot_rejects_traversal_and_absolute_paths(
    tmp_path: Path,
    unsafe_target: str,
) -> None:
    applier = RepositoryFileApplier()

    with pytest.raises(FileApplicationSecurityError, match="Unsafe target file path"):
        applier.capture_snapshot(tmp_path, unsafe_target)


def test_capture_snapshot_rejects_unauthorized_or_sensitive_target(tmp_path: Path) -> None:
    _create_repo_file(tmp_path, "src/allowed.py", "x = 1\n")
    _create_repo_file(tmp_path, "src/other.py", "y = 2\n")
    _create_repo_file(tmp_path, ".env", "API_KEY=secret\n")
    applier = RepositoryFileApplier()
    context = _make_context(tmp_path, (Path("src/allowed.py"), Path(".env")))

    with pytest.raises(FileApplicationSecurityError, match="not authorized"):
        applier.capture_snapshot(tmp_path, "src/other.py", repository_context=context)

    with pytest.raises(FileApplicationSecurityError, match="sensitive"):
        applier.capture_snapshot(tmp_path, ".env", repository_context=context)


# --- Application & Atomic Replacement tests ---


def test_apply_writes_generated_code_preserves_permissions_and_cleans_temps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = _create_repo_file(tmp_path, "calculator.py", "def add(a, b):\n    return a - b\n")
    if os.name != "nt":
        os.chmod(target, 0o755)
    expected_mode = stat.S_IMODE(target.stat().st_mode)

    chmod_calls: list[int] = []
    real_chmod = os.chmod

    def spy_chmod(path: os.PathLike[str] | str, mode: int) -> None:
        chmod_calls.append(mode)
        real_chmod(path, mode)

    monkeypatch.setattr(os, "chmod", spy_chmod)

    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "calculator.py")

    new_code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    applier.apply(tmp_path, snapshot, new_code)

    assert target.read_text(encoding="utf-8") == new_code
    assert stat.S_IMODE(target.stat().st_mode) == expected_mode
    assert expected_mode in chmod_calls
    leftover_temps = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftover_temps == []


def test_apply_leaves_original_untouched_when_temp_creation_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = "def add(a, b):\n    return a - b\n"
    target = _create_repo_file(tmp_path, "calculator.py", original)
    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "calculator.py")

    def fail_mkstemp(*args: object, **kwargs: object) -> tuple[int, str]:
        raise OSError("Cannot create temporary file")

    monkeypatch.setattr("tempfile.mkstemp", fail_mkstemp)

    with pytest.raises(FileApplicationError, match="Failed to apply code"):
        applier.apply(tmp_path, snapshot, "def add(a, b):\n    return a + b\n")

    assert target.read_text(encoding="utf-8") == original


def test_apply_leaves_original_untouched_when_temp_write_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = "def add(a, b):\n    return a - b\n"
    target = _create_repo_file(tmp_path, "calculator.py", original)
    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "calculator.py")

    def fail_write(*args: object, **kwargs: object) -> Path:
        raise OSError("Disk full during write")

    monkeypatch.setattr(RepositoryFileApplier, "_write_temp_file", staticmethod(fail_write))

    with pytest.raises(FileApplicationError, match="Disk full during write"):
        applier.apply(tmp_path, snapshot, "def add(a, b):\n    return a + b\n")

    assert target.read_text(encoding="utf-8") == original
    assert [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []


def test_apply_recovers_and_restores_original_bytes_on_replacement_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = "def add(a, b):\n    return a - b\n"
    target = _create_repo_file(tmp_path, "calculator.py", original)
    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "calculator.py")

    real_replace = os.replace
    attempts = 0

    def corrupt_then_fail_replace(src: os.PathLike[str] | str, dst: os.PathLike[str] | str) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            Path(dst).write_text("CORRUPTED PARTIAL STATE", encoding="utf-8")
            raise OSError("Simulated failure after replacement")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", corrupt_then_fail_replace)

    with pytest.raises(FileApplicationError, match="Simulated failure after replacement"):
        applier.apply(tmp_path, snapshot, "def add(a, b):\n    return a + b\n")

    assert target.read_bytes() == snapshot.original_bytes
    assert [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []


def test_apply_reports_rollback_failure_preserving_original_cause(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = "def add(a, b):\n    return a - b\n"
    _create_repo_file(tmp_path, "calculator.py", original)
    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "calculator.py")

    def fail_replace(src: os.PathLike[str] | str, dst: os.PathLike[str] | str) -> None:
        raise OSError("Primary replace failed")

    def fail_restore(*args: object, **kwargs: object) -> None:
        raise OSError("Rollback write failed")

    monkeypatch.setattr(os, "replace", fail_replace)
    monkeypatch.setattr(applier, "_restore_original", fail_restore)

    with pytest.raises(FileApplicationError) as exc_info:
        applier.apply(tmp_path, snapshot, "def add(a, b):\n    return a + b\n")

    message = str(exc_info.value)
    assert "Primary replace failed" in message
    assert "rollback also failed: Rollback write failed" in message
    assert isinstance(exc_info.value.__cause__, OSError)


# --- Optimistic Concurrency tests ---


def test_apply_succeeds_when_file_is_unchanged(tmp_path: Path) -> None:
    target = _create_repo_file(tmp_path, "app.py", "value = 1\n")
    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "app.py")

    applier.apply(tmp_path, snapshot, "value = 2\n")

    assert target.read_text(encoding="utf-8") == "value = 2\n"


def test_apply_raises_conflict_and_leaves_modified_file_untouched(tmp_path: Path) -> None:
    target = _create_repo_file(tmp_path, "app.py", "value = 1\n")
    applier = RepositoryFileApplier()
    snapshot = applier.capture_snapshot(tmp_path, "app.py")

    user_edit = "value = 999  # user edited concurrently\n"
    target.write_text(user_edit, encoding="utf-8")

    with pytest.raises(FileApplicationConflictError, match="modified after baseline"):
        applier.apply(tmp_path, snapshot, "value = 2\n")

    assert target.read_text(encoding="utf-8") == user_edit


def test_existing_snapshot_remains_baseline_across_retries(tmp_path: Path) -> None:
    target = _create_repo_file(tmp_path, "app.py", "value = 1\n")
    applier = RepositoryFileApplier()
    initial_snapshot = applier.capture_snapshot(tmp_path, "app.py")

    # External edit between attempt 1 and attempt 2 cannot succeed against initial baseline.
    external_edit = "value = 42\n"
    target.write_text(external_edit, encoding="utf-8")

    with pytest.raises(FileApplicationConflictError):
        applier.apply(tmp_path, initial_snapshot, "value = 2\n")

    assert target.read_text(encoding="utf-8") == external_edit
