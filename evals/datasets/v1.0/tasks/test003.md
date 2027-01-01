# TEST003: Write unit tests for a stateful file-backed repository

## Task ID

test003

## Category

Test engineering

## Difficulty

Hard

## Language

Python

## Problem description

`task_repository.py` implements `TaskRepository`, a stateful JSON file-backed persistence layer supporting task creation, retrieval, updates, deletion, filtering, storage validation, and atomic write-failure recovery. The existing `test_task_repository.py` file contains only minimal placeholder tests.

Your task is to write a comprehensive unit test suite in `test_task_repository.py` using temporary directories and deterministic filesystem failure injection without modifying `task_repository.py`.

## Requirements

1. Edit **only** `test_task_repository.py`. Do **not** modify `task_repository.py`.
2. Use pytest temporary directories (`tmp_path`) so every test runs in isolated storage without touching real repository files.
3. Use deterministic failure injection (via `TaskRepository(file_path, writer=...)`) rather than OS file permission changes (`chmod`), which behave inconsistently across container environments.
4. Cover all specified behaviour in `test_task_repository.py`:
   - full CRUD lifecycle (`create_task`, `get_task`, `update_task`, `delete_task`, `list_tasks`),
   - persistence across independent `TaskRepository(file_path)` instances pointing to the same JSON file,
   - missing storage file behaviour (`list_tasks()` returns `[]`; `get_task`/`update_task`/`delete_task` raise `TaskNotFoundError`),
   - corrupted JSON file handling raising `CorruptedStorageError`,
   - invalid stored schema/data inside existing JSON (e.g., non-list root, malformed record fields, duplicate IDs in JSON) raising `CorruptedStorageError`,
   - duplicate `task_id` creation raising `DuplicateTaskError` without altering stored tasks,
   - filtering in `list_tasks(status=..., min_priority=...)` and invalid filter validation raising `TaskValidationError`,
   - write failures via injected `writer` raising `StorageWriteError` while leaving previous stored data intact across subsequent reads/instances,
   - input/output dict isolation (mutating returned task dicts does not corrupt stored state).

## Public interface (`task_repository.py`)

```python
class TaskRepositoryError(Exception): ...
class TaskValidationError(ValueError, TaskRepositoryError): ...
class DuplicateTaskError(TaskRepositoryError): ...
class TaskNotFoundError(KeyError, TaskRepositoryError): ...
class CorruptedStorageError(TaskRepositoryError): ...
class StorageWriteError(OSError, TaskRepositoryError): ...


class TaskRepository:
    def __init__(
        self,
        file_path: Path | str,
        *,
        writer: Callable[[Path, str], None] | None = None,
    ) -> None: ...

    def create_task(
        self,
        task_id: str,
        title: str,
        *,
        status: str = "todo",
        priority: int = 3,
    ) -> dict[str, Any]: ...

    def get_task(self, task_id: str) -> dict[str, Any]: ...

    def update_task(
        self,
        task_id: str,
        *,
        title: str | None = None,
        status: str | None = None,
        priority: int | None = None,
    ) -> dict[str, Any]: ...

    def delete_task(self, task_id: str) -> None: ...

    def list_tasks(
        self,
        *,
        status: str | None = None,
        min_priority: int | None = None,
    ) -> list[dict[str, Any]]: ...
```

## Constraints

- Edit only `test_task_repository.py`. Do not modify production code.
- Use only the Python standard library and `pytest`.
- Keep tests deterministic and strictly isolated with temporary paths.

## Expected repository behaviour

- **Task fields:** `"id"` (non-empty `str`), `"title"` (non-empty `str`), `"status"` (`"todo"`, `"in_progress"`, or `"done"`), `"priority"` (`int` in `1..5`, excluding `bool`).
- **Atomic write & recovery:** When `writer` is `None` (default), persistence writes to a temporary file in the target directory and atomically replaces the target file via `os.replace`. When an injected `writer(file_path, payload_text)` is supplied as a deterministic failure-injection mechanism, a failing `writer` must raise before modifying the target file so previously saved data on disk remains intact (converting exceptions into `StorageWriteError`).
- **Corrupted or invalid storage:** Malformed JSON, non-list JSON, malformed task items, or duplicate IDs inside storage raise `CorruptedStorageError`.

## Acceptance criteria

- `task_repository.py` remains byte-for-byte unmodified.
- All tests in `test_task_repository.py` pass against `task_repository.py`.
- Submitted tests detect all seeded repository persistence, error-handling, filtering, and recovery defects during evaluation.
