from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeededMutation:
    """Seeded buggy variant of task_repository.py for mutation testing."""

    mutation_id: str
    description: str
    source: str


_BASE_HEADER = """from __future__ import annotations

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
    pass


class TaskValidationError(ValueError, TaskRepositoryError):
    pass


class DuplicateTaskError(TaskRepositoryError):
    pass


class TaskNotFoundError(KeyError, TaskRepositoryError):
    pass


class CorruptedStorageError(TaskRepositoryError):
    pass


class StorageWriteError(OSError, TaskRepositoryError):
    pass


def _validate_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TaskValidationError(f"'{name}' must be a non-empty string.")
    return value


def _validate_status(value: object) -> str:
    if not isinstance(value, str) or value not in VALID_STATUSES:
        raise TaskValidationError("Invalid status.")
    return value


def _validate_priority(value: object, name: str = "priority") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= 5):
        raise TaskValidationError("Invalid priority.")
    return value


def _atomic_default_write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, delete=False
        ) as handle:
            tmp_path = handle.name
            handle.write(content)
            handle.flush()
        os.replace(tmp_path, target)
    except OSError:
        if tmp_path is not None:
            Path(tmp_path).unlink(missing_ok=True)
        raise
"""

_TAIL_TEMPLATE = """
    def _validate_stored_task(self, entry: object, seen_ids: set[str]) -> dict[str, Any]:
        if not isinstance(entry, dict) or set(entry) != TASK_FIELDS:
            raise CorruptedStorageError("Invalid entry.")
        tid, title, status, prio = entry["id"], entry["title"], entry["status"], entry["priority"]
        if not isinstance(tid, str) or not tid.strip() or tid in seen_ids:
            raise CorruptedStorageError("Invalid or duplicate id.")
        seen_ids.add(tid)
        if not isinstance(title, str) or not title.strip():
            raise CorruptedStorageError("Invalid title.")
        if not isinstance(status, str) or status not in VALID_STATUSES:
            raise CorruptedStorageError("Invalid status.")
        if isinstance(prio, bool) or not isinstance(prio, int) or not (1 <= prio <= 5):
            raise CorruptedStorageError("Invalid priority.")
        return {"id": tid, "title": title, "status": status, "priority": prio}

    def _load_tasks(self) -> list[dict[str, Any]]:
        if not self._file_path.exists():
            return []
        try:
            raw_text = self._file_path.read_text(encoding="utf-8")
            parsed = json.loads(raw_text)
        except Exception as exc:
            raise CorruptedStorageError(str(exc)) from exc
        if not isinstance(parsed, list):
            raise CorruptedStorageError("Root must be a list.")
        seen: set[str] = set()
        return [self._validate_stored_task(item, seen) for item in parsed]

    def _persist_tasks(self, tasks: list[dict[str, Any]]) -> None:
        serialized = json.dumps(tasks, indent=2)
        writer_fn = (
            self._writer if self._writer is not None else _atomic_default_write
        )
        try:
            writer_fn(self._file_path, serialized)
        except StorageWriteError:
            raise
        except Exception as exc:
            raise StorageWriteError(str(exc)) from exc

    def create_task(
        self, task_id: str, title: str, *, status: str = "todo", priority: int = 3
    ) -> dict[str, Any]:
        clean_id = _validate_non_empty_str(task_id, "task_id")
        clean_title = _validate_non_empty_str(title, "title")
        clean_status = _validate_status(status)
        clean_priority = _validate_priority(priority)
        tasks = self._load_tasks()
        if any(item["id"] == clean_id for item in tasks):
            raise DuplicateTaskError(clean_id)
        new_task = {
            "id": clean_id,
            "title": clean_title,
            "status": clean_status,
            "priority": clean_priority,
        }
        self._persist_tasks([*tasks, new_task])
        return copy.deepcopy(new_task)

    def get_task(self, task_id: str) -> dict[str, Any]:
        clean_id = _validate_non_empty_str(task_id, "task_id")
        for item in self._load_tasks():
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
        clean_id = _validate_non_empty_str(task_id, "task_id")
        if title is None and status is None and priority is None:
            raise TaskValidationError("No fields.")
        vt = _validate_non_empty_str(title, "title") if title is not None else None
        vs = _validate_status(status) if status is not None else None
        vp = _validate_priority(priority) if priority is not None else None
        tasks = self._load_tasks()
        for idx, item in enumerate(tasks):
            if item["id"] == clean_id:
                nxt = copy.deepcopy(item)
                if vt is not None:
                    nxt["title"] = vt
                if vs is not None:
                    nxt["status"] = vs
                if vp is not None:
                    nxt["priority"] = vp
                all_next = list(tasks)
                all_next[idx] = nxt
                self._persist_tasks(all_next)
                return copy.deepcopy(nxt)
        raise TaskNotFoundError(clean_id)

    def delete_task(self, task_id: str) -> None:
        clean_id = _validate_non_empty_str(task_id, "task_id")
        tasks = self._load_tasks()
        rem = [i for i in tasks if i["id"] != clean_id]
        if len(rem) == len(tasks):
            raise TaskNotFoundError(clean_id)
        self._persist_tasks(rem)

    def list_tasks(
        self,
        *,
        status: str | None = None,
        min_priority: int | None = None,
    ) -> list[dict[str, Any]]:
        vs = _validate_status(status) if status is not None else None
        vp = _validate_priority(min_priority, "min_priority") if min_priority is not None else None
        tasks = self._load_tasks()
        return copy.deepcopy(
            [
                i
                for i in tasks
                if (vs is None or i["status"] == vs) and (vp is None or i["priority"] >= vp)
            ]
        )
"""

_CLASS_INIT = """
class TaskRepository:
    def __init__(
        self, file_path: Path | str, *, writer: Callable[[Path, str], None] | None = None
    ) -> None:
        self._file_path = Path(file_path)
        self._writer = writer
"""


MUTATIONS: tuple[SeededMutation, ...] = (
    SeededMutation(
        mutation_id="does_not_persist_across_instances",
        description="Stores created tasks only in memory and omits persisting updates to disk.",
        source=(
            _BASE_HEADER
            + _CLASS_INIT
            + "        self._mem: list[dict[str, Any]] = []\n"
            + _TAIL_TEMPLATE
        )
        .replace(
            "        self._persist_tasks([*tasks, new_task])",
            "        self._mem = [*tasks, new_task]",
        )
        .replace(
            "        if not self._file_path.exists():\n            return []",
            "        if not self._file_path.exists():\n            return copy.deepcopy(self._mem)",
        ),
    ),
    SeededMutation(
        mutation_id="allows_duplicate_task_ids",
        description="Silently overwrites duplicate task_id instead of raising DuplicateTaskError.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            '        if any(item["id"] == clean_id for item in tasks):\n'
            "            raise DuplicateTaskError(clean_id)",
            '        tasks = [item for item in tasks if item["id"] != clean_id]',
        ),
    ),
    SeededMutation(
        mutation_id="ignores_corrupted_json",
        description="Returns empty list instead of raising CorruptedStorageError.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            "        except Exception as exc:\n"
            "            raise CorruptedStorageError(str(exc)) from exc",
            "        except Exception:\n            return []",
        ),
    ),
    SeededMutation(
        mutation_id="ignores_invalid_stored_schema",
        description="Accepts invalid stored data/schema without raising CorruptedStorageError.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            "        return [self._validate_stored_task(item, seen) for item in parsed]",
            "        return list(parsed)",
        ),
    ),
    SeededMutation(
        mutation_id="update_skips_persisting_to_disk",
        description="Returns updated task without persisting the update back to disk.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            "                self._persist_tasks(all_next)",
            "                pass",
        ),
    ),
    SeededMutation(
        mutation_id="delete_ignores_missing_task",
        description="Ignores deleting a nonexistent task ID instead of raising TaskNotFoundError.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            "        if len(rem) == len(tasks):\n            raise TaskNotFoundError(clean_id)",
            "        pass",
        ),
    ),
    SeededMutation(
        mutation_id="list_tasks_ignores_filters",
        description="Returns all tasks ignoring status and min_priority filters.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            "        return copy.deepcopy(\n"
            "            [\n"
            "                i\n"
            "                for i in tasks\n"
            '                if (vs is None or i["status"] == vs)'
            ' and (vp is None or i["priority"] >= vp)\n'
            "            ]\n"
            "        )",
            "        return copy.deepcopy(tasks)",
        ),
    ),
    SeededMutation(
        mutation_id="write_failure_corrupts_storage_or_swallows_error",
        description="Corrupts existing storage file before writer fails.",
        source=(_BASE_HEADER + _CLASS_INIT + _TAIL_TEMPLATE).replace(
            "        writer_fn = (\n"
            "            self._writer if self._writer is not None else _atomic_default_write\n"
            "        )",
            "        if self._file_path.exists():\n"
            "            self._file_path.write_text('{corrupted', encoding='utf-8')\n"
            "        writer_fn = (\n"
            "            self._writer if self._writer is not None else _atomic_default_write\n"
            "        )",
        ),
    ),
)
