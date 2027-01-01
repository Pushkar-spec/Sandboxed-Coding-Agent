from __future__ import annotations

from typing import Any


class JSONFileError(Exception):
    """Raised when a JSON file cannot be decoded, parsed, or does not have a dict root."""


def load_json_file(path: str) -> dict[str, Any]:
    """Load and return a JSON object (dict) from a UTF-8 file at ``path``."""

    raise NotImplementedError("load_json_file is not implemented yet.")
