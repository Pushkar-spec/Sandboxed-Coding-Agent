import copy
from datetime import UTC, datetime

import pytest
from task_sorter import sort_tasks


def test_sort_by_title_ascending() -> None:
    tasks = [
        {"id": 1, "title": "Write docs", "priority": 2, "created_at": "2026-01-03"},
        {"id": 2, "title": "Add tests", "priority": 1, "created_at": "2026-01-01"},
        {"id": 3, "title": "Build CLI", "priority": 3, "created_at": "2026-01-02"},
    ]

    result = sort_tasks(tasks, "title")

    assert [task["title"] for task in result] == ["Add tests", "Build CLI", "Write docs"]


def test_sort_by_priority_and_created_at() -> None:
    tasks = [
        {"id": 1, "title": "A", "priority": 3, "created_at": "2026-01-03T09:00:00"},
        {"id": 2, "title": "B", "priority": 1, "created_at": "2026-01-01T09:00:00"},
        {"id": 3, "title": "C", "priority": 2, "created_at": "2026-01-02T09:00:00"},
    ]

    by_priority = sort_tasks(tasks, "priority")
    by_created = sort_tasks(tasks, "created_at")

    assert [task["id"] for task in by_priority] == [2, 3, 1]
    assert [task["id"] for task in by_created] == [2, 3, 1]


def test_sort_descending() -> None:
    tasks = [
        {"id": 1, "title": "Low", "priority": 1, "created_at": "2026-01-01"},
        {"id": 2, "title": "High", "priority": 3, "created_at": "2026-01-03"},
        {"id": 3, "title": "Medium", "priority": 2, "created_at": "2026-01-02"},
    ]

    result = sort_tasks(tasks, "priority", descending=True)

    assert [task["priority"] for task in result] == [3, 2, 1]


def test_empty_collection_and_input_unchanged() -> None:
    assert sort_tasks([], "priority") == []

    tasks = [
        {
            "id": 1,
            "title": "Z",
            "priority": 2,
            "created_at": "2026-01-02",
            "meta": {"labels": ["docs"]},
        },
        {
            "id": 2,
            "title": "A",
            "priority": 1,
            "created_at": "2026-01-01",
            "meta": {"labels": ["core"]},
        },
    ]
    baseline = copy.deepcopy(tasks)

    result = sort_tasks(tasks, "title")

    assert result is not tasks
    assert tasks == baseline


def test_unsupported_sort_field_raises_value_error() -> None:
    tasks = [{"id": 1, "title": "Task", "priority": 1, "created_at": "2026-01-01"}]

    with pytest.raises(ValueError):
        sort_tasks(tasks, "status")

    with pytest.raises(ValueError):
        sort_tasks([], "status")


def test_datetime_comparability_and_mixed_timezone_rejection() -> None:
    aware_tasks = [
        {"id": 1, "title": "Later", "priority": 1, "created_at": datetime(2026, 1, 2, tzinfo=UTC)},
        {
            "id": 2,
            "title": "Earlier",
            "priority": 1,
            "created_at": datetime(2026, 1, 1, tzinfo=UTC),
        },
    ]
    assert [t["id"] for t in sort_tasks(aware_tasks, "created_at")] == [2, 1]

    mixed_tz_tasks = [
        {"id": 1, "title": "Aware", "priority": 1, "created_at": datetime(2026, 1, 2, tzinfo=UTC)},
        {"id": 2, "title": "Naive", "priority": 1, "created_at": datetime(2026, 1, 1)},
    ]
    with pytest.raises(ValueError):
        sort_tasks(mixed_tz_tasks, "created_at")
