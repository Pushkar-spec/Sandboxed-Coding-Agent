from typing import Any

ALLOWED_STATUSES = frozenset({"TODO", "IN_PROGRESS", "COMPLETED"})


def update_task_status(
    tasks: list[dict[str, Any]],
    task_id: int,
    new_status: str,
) -> list[dict[str, Any]]:
    if new_status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid task status: '{new_status}'")

    updated_tasks = list(tasks)
    found = False

    for task in updated_tasks:
        if task.get("id") == task_id:
            task["status"] = new_status
            found = True

    if not found:
        raise KeyError(f"Task {task_id} not found")

    return updated_tasks
