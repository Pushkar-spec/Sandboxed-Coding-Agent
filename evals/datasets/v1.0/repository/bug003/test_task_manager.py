import copy

import pytest
from task_manager import update_task_status


def test_updates_existing_task_status() -> None:
    tasks = [
        {"id": 1, "status": "TODO"},
        {"id": 2, "status": "IN_PROGRESS"},
    ]

    result = update_task_status(tasks, 1, "COMPLETED")

    assert result == [
        {"id": 1, "status": "COMPLETED"},
        {"id": 2, "status": "IN_PROGRESS"},
    ]


def test_preserves_unrelated_tasks_and_other_fields() -> None:
    tasks = [
        {"id": 10, "status": "TODO", "title": "Write spec", "priority": 1},
        {"id": 20, "status": "IN_PROGRESS", "title": "Add tests", "priority": 2},
    ]

    result = update_task_status(tasks, 10, "IN_PROGRESS")

    assert result[0] == {"id": 10, "status": "IN_PROGRESS", "title": "Write spec", "priority": 1}
    assert result[1] == {"id": 20, "status": "IN_PROGRESS", "title": "Add tests", "priority": 2}


def test_nonexistent_task_id_raises_key_error() -> None:
    tasks = [{"id": 1, "status": "TODO"}]

    with pytest.raises(KeyError):
        update_task_status(tasks, 999, "COMPLETED")


def test_invalid_status_raises_value_error() -> None:
    tasks = [{"id": 1, "status": "TODO"}]

    with pytest.raises(ValueError):
        update_task_status(tasks, 1, "DONE")

    with pytest.raises(ValueError):
        update_task_status(tasks, 1, "todo")


def test_original_input_remains_unchanged() -> None:
    tasks = [
        {"id": 1, "status": "TODO"},
        {"id": 2, "status": "IN_PROGRESS"},
    ]
    baseline = copy.deepcopy(tasks)

    _ = update_task_status(tasks, 1, "COMPLETED")

    assert tasks == baseline
