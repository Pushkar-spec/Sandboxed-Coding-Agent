# FEAT001: Implement task sorting utility

## Task ID

feat001

## Category

Feature implementation

## Difficulty

Easy

## Language

Python

## Problem description

A task-management system needs a reusable function to sort collections of task dictionaries by different fields while keeping the original input unchanged and preserving deterministic ordering.

## Required functionality

1. Implement `sort_tasks(tasks, sort_by, descending=False)` in `task_sorter.py`.
2. Support sorting by `"title"`, `"priority"`, and `"created_at"`.
3. Support ascending (`descending=False`) and descending (`descending=True`) order.
4. Return a new list without modifying the input `tasks` collection or any task dictionaries.
5. Preserve deterministic relative order (stable sort) when multiple tasks have equal sort values, in both ascending and descending modes.
6. Handle empty collections by returning an empty list.
7. Reject any unsupported `sort_by` field name with `ValueError`.
8. Validate sort field values on each task and reject missing or invalid values with `ValueError`.

## Function or class interface

```python
def sort_tasks(
    tasks: list[dict[str, Any]],
    sort_by: str,
    descending: bool = False,
) -> list[dict[str, Any]]:
    ...
```

## Constraints

- Work only within the provided repository.
- Do not introduce unnecessary external dependencies.
- Do not mutate `tasks` or any nested dictionaries.
- Do not hardcode outputs for individual test cases.

## Expected behaviour

- **Supported fields:** Only `"title"`, `"priority"`, and `"created_at"` are allowed. Any other value for `sort_by` raises `ValueError`.
- **Missing or invalid sort values:**
  - If any task is missing the `sort_by` key or has `None` as its value, raise `ValueError`.
  - For `"title"`, values must be `str`; non-string values raise `ValueError`.
  - For `"priority"`, values must be numeric (`int` or `float`, excluding `bool`); mixed `int` and `float` values are supported and sorted numerically. Non-numeric values (including `bool` or `str`) raise `ValueError`.
  - For `"created_at"`, values must be consistently comparable across all tasks: either all `str` (e.g., ISO-8601 timestamps), all timezone-naive `datetime` objects (`tzinfo is None`), or all timezone-aware `datetime` objects (`tzinfo is not None`). Incompatible types (such as mixing `str` with `datetime` or mixing timezone-aware and timezone-naive `datetime` objects) must raise `ValueError`.
- **Input preservation:** Returning a new sorted list must leave `tasks` and nested dictionaries/lists inside task objects unchanged.
- **Stability:** Items with equal sort keys keep their original input order whether `descending` is `False` or `True`.

## Acceptance criteria

- All three supported sort fields (`title`, `priority`, `created_at`) work in ascending and descending order.
- Original input collection remains untouched.
- Ties preserve original relative order deterministically.
- Empty list returns `[]` after validating `sort_by`.
- Unsupported `sort_by` fields and missing/`None`/invalid/incompatible sort values raise `ValueError` (even when `tasks` is empty).
- All public tests pass without regressions.
