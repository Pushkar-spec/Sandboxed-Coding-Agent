from pathlib import Path, PurePosixPath, PureWindowsPath


def normalize_safe_relative_path(raw_path: str | Path) -> str:
    """Validate and normalize a relative path to POSIX form across platforms.

    Raises ValueError for empty, whitespace-padded, absolute, drive-qualified,
    UNC, NUL-containing, or traversal paths.
    """

    raw = str(raw_path)

    if not raw or raw != raw.strip() or "\x00" in raw:
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    if any(ord(ch) < 32 for ch in raw):
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    if raw.startswith(("/", "\\")) or raw.endswith(("/", "\\")):
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    if "//" in raw or "\\\\" in raw:
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    windows_path = PureWindowsPath(raw)
    posix_path = PurePosixPath(raw)

    if (
        windows_path.is_absolute()
        or posix_path.is_absolute()
        or bool(windows_path.drive)
        or bool(windows_path.root)
        or (len(windows_path.parts) > 0 and ":" in windows_path.parts[0])
    ):
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    normalized = raw.replace("\\", "/")
    parts = normalized.split("/")

    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    if ".." in windows_path.parts or ".." in posix_path.parts:
        raise ValueError(f"Unsafe target file path: '{raw_path}'")

    return "/".join(parts)
