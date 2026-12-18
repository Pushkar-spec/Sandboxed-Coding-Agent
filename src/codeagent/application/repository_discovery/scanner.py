import os
from pathlib import Path


class RepositoryScanner:
    """Discover files and directories inside a repository."""

    IGNORED_DIRECTORIES = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
    }

    def scan(self, root: Path) -> list[Path]:
        """Return all discovered paths relative to the repository root."""
        if not root.exists():
            raise FileNotFoundError(f"Repository does not exist: {root}")

        if not root.is_dir():
            raise NotADirectoryError(f"Repository path is not a directory: {root}")

        discovered_paths: list[Path] = []

        for current_root, directories, files in os.walk(root):
            directories[:] = [
                directory for directory in directories if directory not in self.IGNORED_DIRECTORIES
            ]

            current_path = Path(current_root)

            for directory in directories:
                discovered_paths.append((current_path / directory).relative_to(root))

            for file in files:
                discovered_paths.append((current_path / file).relative_to(root))

        return sorted(discovered_paths)
