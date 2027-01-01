from __future__ import annotations

import copy
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

VALID_STATUSES = frozenset({"todo", "in_progress", "done"})
TASK_FIELDS = frozenset({"id", "title", "status", "priority"})


class TaskRepositoryError(Exception):
    """Base exception for TaskRepository errors."""


class TaskValidationError(ValueError, TaskRepositoryError):
    """Raised when task fields or query filters are invalid."""


class DuplicateTaskError(TaskRepositoryError):
    """Raised when attempting to create a task with an existing ID."""


class TaskNotFoundError(KeyError, TaskRepositoryError):
    """Raised when a requested task ID does not exist."""


class CorruptedStorageError(TaskRepositoryError):
    """Raised when the backing JSON file contains invalid JSON or malformed data."""


class StorageWriteError(OSError, TaskRepositoryError):
    """Raised when persisting tasks to the backing storage fails."""


def _validate_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TaskValidationError(f"'{name}' must be a non-empty string.")
    return value


def _validate_status(value: object) -> str:
    if not isinstance(value, str) or value not in VALID_STATUSES:
        raise TaskValidationError("'status' must be one of 'todo', 'in_progress', or 'done'.")
    return value


def _validate_priority(value: object, name: str = "priority") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= 5):
        raise TaskValidationError(f"'{name}' must be an integer between 1 and 5.")
    return value


def _atomic_default_write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(content)
            handle.flush()
        os.replace(tmp_path, target)
    except OSError:
        if tmp_path is not None:
            Path(tmp_path).unlink(missing_ok=True)
        raise


class TaskRepository:
    """JSON file-backed repository storing task dictionaries."""

    def __init__(
        self,
        file_path: Path | str,
        *,
        writer: Callable[[Path, str], None] | None = None,
    ) -> None:
        self._file_path = Path(file_path)
        if writer is not None and not callable(writer):
            raise TaskValidationError("'writer' must be callable when provided.")
        self._writer = writer

    def _validate_stored_task(self, entry: object, seen_ids: set[str]) -> dict[str, Any]:
        if not isinstance(entry, dict) or set(entry) != TASK_FIELDS:
            raise CorruptedStorageError("Stored task entry has invalid structure.")

        task_id = entry["id"]
        title = entry["title"]
        status = entry["status"]
        priority = entry["priority"]

        if not isinstance(task_id, str) or not task_id.strip():
            raise CorruptedStorageError("Stored task 'id' must be a non-empty string.")
        if task_id in seen_ids:
            raise CorruptedStorageError(f"Duplicate task ID '{task_id}' in storage.")
        seen_ids.add(task_id)

        if not isinstance(title, str) or not title.strip():
            raise CorruptedStorageError("Stored task 'title' must be a non-empty string.")
        if not isinstance(status, str) or status not in VALID_STATUSES:
            raise CorruptedStorageError("Stored task 'status' is invalid.")
        if isinstance(priority, bool) or not isinstance(priority, int) or not (1 <= priority <= 5):
            raise CorruptedStorageError("Stored task 'priority' must be an integer in 1..5.")

        return {
            "id": task_id,
            "title": title,
            "status": status,
            "priority": priority,
        }

    def _load_tasks(self) -> list[dict[str, Any]]:
        if not self._file_path.exists():
            return []
        try:
            raw_text = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise CorruptedStorageError(f"Failed to read storage file: {exc}") from exc

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise CorruptedStorageError(f"Storage file contains invalid JSON: {exc}") from exc

        if not isinstance(parsed, list):
            raise CorruptedStorageError("Storage root JSON value must be a list.")

        seen_ids: set[str] = set()
        return [self._validate_stored_task(item, seen_ids) for item in parsed]

    def _persist_tasks(self, tasks: list[dict[str, Any]]) -> None:
        serialized = json.dumps(tasks, indent=2)
        writer_fn = self._writer if self._writer is not None else _atomic_default_write
        try:
            writer_fn(self._file_path, serialized)
        except StorageWriteError:
            raise
        except Exception as exc:
            raise StorageWriteError(f"Failed to write tasks to '{self._file_path}': {exc}") from exc

    def create_task(
        self,
        task_id: str,
        title: str,
        *,
        status: str = "todo",
        priority: int = 3,
    ) -> dict[str, Any]:
        """Create and persist a new task record."""

        clean_id = _validate_non_empty_str(task_id, "task_id")
        clean_title = _validate_non_empty_str(title, "title")
        clean_status = _validate_status(status)
        clean_priority = _validate_priority(priority)

        tasks = self._load_tasks()
        if any(item["id"] == clean_id for item in tasks):
            raise DuplicateTaskError(f"Task '{clean_id}' already exists.")

        new_task: dict[str, Any] = {
            "id": clean_id,
            "title": clean_title,
            "status": clean_status,
            "priority": clean_priority,
        }
        updated = [*tasks, new_task]
        self._persist_tasks(updated)
        return copy.deepcopy(new_task)

    def get_task(self, task_id: str) -> dict[str, Any]:
        """Retrieve a task copy by ID or raise TaskNotFoundError."""

        clean_id = _validate_non_empty_str(task_id, "task_id")
        tasks = self._load_tasks()
        for item in tasks:
            if item["id"] == clean_id:
                return copy.deepcopy(item)
        raise TaskNotFoundError(clean_id)

    def update_task(
        self,
        task_id: str,
        *,
        title: str | None = None,
        status: str | None = None,
        priority: int | None = None,
    ) -> dict[str, Any]:
        """Update one or more fields of an existing task and persist changes."""

        clean_id = _validate_non_empty_str(task_id, "task_id")
        if title is None and status is None and priority is None:
            raise TaskValidationError("At least one field must be provided for update.")

        validated_title = _validate_non_empty_str(title, "title") if title is not None else None
        validated_status = _validate_status(status) if status is not None else None
        validated_priority = _validate_priority(priority) if priority is not None else None

        tasks = self._load_tasks()
        target_index: int | None = None
        for idx, item in enumerate(tasks):
            if item["id"] == clean_id:
                target_index = idx
                break

        if target_index is None:
            raise TaskNotFoundError(clean_id)

        updated_task = copy.deepcopy(tasks[target_index])
        if validated_title is not None:
            updated_task["title"] = validated_title
        if validated_status is not None:
            updated_task["status"] = validated_status
        if validated_priority is not None:
            updated_task["priority"] = validated_priority

        next_tasks = list(tasks)
        next_tasks[target_index] = updated_task
        self._persist_tasks(next_tasks)
        return copy.deepcopy(updated_task)

    def delete_task(self, task_id: str) -> None:
        """Delete an existing task by ID or raise TaskNotFoundError."""

        clean_id = _validate_non_empty_str(task_id, "task_id")
        tasks = self._load_tasks()
        remaining = [item for item in tasks if item["id"] != clean_id]
        if len(remaining) == len(tasks):
            raise TaskNotFoundError(clean_id)
        self._persist_tasks(remaining)

    def list_tasks(
        self,
        *,
        status: str | None = None,
        min_priority: int | None = None,
    ) -> list[dict[str, Any]]:
        """List stored tasks matching optional status and min_priority filters."""

        validated_status = _validate_status(status) if status is not None else None
        validated_min_priority = (
            _validate_priority(min_priority, "min_priority") if min_priority is not None else None
        )

        tasks = self._load_tasks()
        filtered = [
            item
            for item in tasks
            if (validated_status is None or item["status"] == validated_status)
            and (validated_min_priority is None or item["priority"] >= validated_min_priority)
        ]
        return copy.deepcopy(filtered)
