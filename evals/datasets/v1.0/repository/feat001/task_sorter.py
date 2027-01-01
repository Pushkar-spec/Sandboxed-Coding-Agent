from typing import Any

SUPPORTED_SORT_FIELDS = frozenset({"title", "priority", "created_at"})


def sort_tasks(
    tasks: list[dict[str, Any]],
    sort_by: str,
    descending: bool = False,
) -> list[dict[str, Any]]:
    """Return a new list of tasks sorted deterministically by ``sort_by``."""

    raise NotImplementedError("sort_tasks is not implemented yet.")
