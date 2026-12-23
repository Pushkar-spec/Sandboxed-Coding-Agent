import os
import time
from pathlib import Path
from typing import Literal

from codeagent.application.repository_discovery.models import RepositoryLimitError


class RepositoryScanner:
    """Discover files and directories inside a repository."""

    IGNORED_DIRECTORIES = {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "dist",
        "build",
        ".tox",
        ".nox",
        ".eggs",
        "htmlcov",
    }

    def __init__(
        self,
        max_scanned_files: int = 5_000,
        max_scan_time_s: float = 10.0,
        limit_policy: Literal["error", "truncate"] = "error",
    ) -> None:
        self.max_scanned_files = max_scanned_files
        self.max_scan_time_s = max_scan_time_s
        self.limit_policy = limit_policy
        self.last_truncated = False
        self.last_warnings: tuple[str, ...] = ()

    def scan(self, root: Path) -> list[Path]:
        """Return discovered paths relative to the repository root within configured limits."""
        if not root.exists():
            raise FileNotFoundError(f"Repository does not exist: {root}")

        if not root.is_dir():
            raise NotADirectoryError(f"Repository path is not a directory: {root}")

        self.last_truncated = False
        self.last_warnings = ()

        discovered_paths: list[Path] = []
        scanned_file_count = 0
        warnings: list[str] = []
        deadline = time.monotonic() + self.max_scan_time_s

        for current_root, directories, files in os.walk(root, followlinks=False):
            if time.monotonic() > deadline:
                message = f"Repository scan exceeded time limit ({self.max_scan_time_s}s)."
                if self.limit_policy == "error":
                    raise RepositoryLimitError(
                        message,
                        limit_name="max_discovery_time_s",
                        limit_value=self.max_scan_time_s,
                        observed_value=self.max_scan_time_s,
                    )
                self.last_truncated = True
                warnings.append(message)
                break

            current_path = Path(current_root)
            directories[:] = sorted(
                directory
                for directory in directories
                if directory not in self.IGNORED_DIRECTORIES
                and not (current_path / directory).is_symlink()
            )

            for directory in directories:
                discovered_paths.append((current_path / directory).relative_to(root))

            limit_hit = False
            for file in sorted(files):
                file_path = current_path / file
                if file_path.is_symlink():
                    continue

                if scanned_file_count >= self.max_scanned_files:
                    message = (
                        f"Repository scan exceeded maximum file count ({self.max_scanned_files})."
                    )
                    if self.limit_policy == "error":
                        raise RepositoryLimitError(
                            message,
                            limit_name="max_scanned_files",
                            limit_value=self.max_scanned_files,
                            observed_value=scanned_file_count + 1,
                        )
                    self.last_truncated = True
                    warnings.append(message)
                    limit_hit = True
                    break

                discovered_paths.append(file_path.relative_to(root))
                scanned_file_count += 1

            if limit_hit:
                directories[:] = []
                break

        self.last_warnings = tuple(warnings)
        return sorted(discovered_paths)
