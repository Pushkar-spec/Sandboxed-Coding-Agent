import copy
from typing import Any

import pytest
from task_manager import update_task_status


def test_sequential_updates_to_different_tasks() -> None:
    initial: list[dict[str, Any]] = [
        {"id": 1, "status": "TODO"},
        {"id": 2, "status": "TODO"},
        {"id": 3, "status": "TODO"},
    ]
    snapshot = copy.deepcopy(initial)

    after_first = update_task_status(initial, 1, "IN_PROGRESS")
    after_second = update_task_status(after_first, 3, "COMPLETED")

    assert initial == snapshot
    assert [t["status"] for t in after_first] == ["IN_PROGRESS", "TODO", "TODO"]
    assert [t["status"] for t in after_second] == ["IN_PROGRESS", "TODO", "COMPLETED"]


def test_first_middle_and_last_task_updates() -> None:
    base = [
        {"id": 100, "status": "TODO"},
        {"id": 200, "status": "TODO"},
        {"id": 300, "status": "TODO"},
    ]

    first = update_task_status(base, 100, "COMPLETED")
    middle = update_task_status(base, 200, "IN_PROGRESS")
    last = update_task_status(base, 300, "COMPLETED")

    assert [t["id"] for t in first] == [100, 200, 300]
    assert first[0]["status"] == "COMPLETED"
    assert first[1]["status"] == "TODO"
    assert middle[1]["status"] == "IN_PROGRESS"
    assert last[2]["status"] == "COMPLETED"


def test_duplicate_task_ids_raise_value_error() -> None:
    tasks = [
        {"id": 1, "status": "TODO"},
        {"id": 1, "status": "IN_PROGRESS"},
        {"id": 2, "status": "TODO"},
    ]
    snapshot = copy.deepcopy(tasks)

    with pytest.raises(ValueError):
        update_task_status(tasks, 1, "COMPLETED")

    assert tasks == snapshot


def test_empty_task_collection_raises_key_error() -> None:
    tasks: list[dict[str, Any]] = []

    with pytest.raises(KeyError):
        update_task_status(tasks, 1, "TODO")

    assert tasks == []


def test_preserves_additional_fields_and_nested_structures() -> None:
    tasks: list[dict[str, Any]] = [
        {
            "id": 7,
            "status": "TODO",
            "meta": {"owner": "alice", "estimate": 3},
            "tags": ["backend", "urgent"],
        },
        {
            "id": 8,
            "status": "IN_PROGRESS",
            "meta": {"owner": "bob", "estimate": 5},
            "tags": ["api"],
        },
    ]
    snapshot = copy.deepcopy(tasks)

    updated = update_task_status(tasks, 7, "COMPLETED")

    assert tasks == snapshot
    assert updated[0]["meta"] == {"owner": "alice", "estimate": 3}
    assert updated[0]["tags"] == ["backend", "urgent"]
    assert updated[1]["meta"] == {"owner": "bob", "estimate": 5}


def test_returned_collection_is_independent_including_nested_objects() -> None:
    tasks: list[dict[str, Any]] = [
        {
            "id": 1,
            "status": "TODO",
            "meta": {"notes": ["initial"]},
            "labels": ["core"],
        },
        {
            "id": 2,
            "status": "TODO",
            "meta": {"notes": ["keep"]},
            "labels": ["ops"],
        },
    ]

    updated = update_task_status(tasks, 1, "IN_PROGRESS")

    assert updated is not tasks
    assert updated[0] is not tasks[0]
    assert updated[1] is not tasks[1]

    updated[0]["meta"]["notes"].append("mutated-in-returned")
    updated[1]["labels"].append("mutated-unrelated")

    assert tasks[0]["status"] == "TODO"
    assert tasks[0]["meta"]["notes"] == ["initial"]
    assert tasks[1]["labels"] == ["ops"]
