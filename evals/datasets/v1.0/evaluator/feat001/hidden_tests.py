import copy
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from task_sorter import sort_tasks


def test_sort_stability_preserved_ascending_and_descending() -> None:
    tasks = [
        {"id": 1, "title": "First", "priority": 2, "created_at": "2026-01-01"},
        {"id": 2, "title": "Low", "priority": 1, "created_at": "2026-01-02"},
        {"id": 3, "title": "Second", "priority": 2, "created_at": "2026-01-03"},
        {"id": 4, "title": "Third", "priority": 2, "created_at": "2026-01-04"},
    ]

    asc = sort_tasks(tasks, "priority", descending=False)
    desc = sort_tasks(tasks, "priority", descending=True)

    assert [t["id"] for t in asc] == [2, 1, 3, 4]
    assert [t["id"] for t in desc] == [1, 3, 4, 2]


def test_mixed_numeric_priorities_and_negative_zero() -> None:
    tasks = [
        {"id": 1, "title": "A", "priority": 2, "created_at": "2026-01-01"},
        {"id": 2, "title": "B", "priority": 1.5, "created_at": "2026-01-02"},
        {"id": 3, "title": "C", "priority": 0, "created_at": "2026-01-03"},
        {"id": 4, "title": "D", "priority": -1, "created_at": "2026-01-04"},
    ]

    result = sort_tasks(tasks, "priority")

    assert [t["id"] for t in result] == [4, 3, 2, 1]


def test_empty_and_single_element_collections() -> None:
    assert sort_tasks([], "title", descending=True) == []
    assert sort_tasks([], "created_at") == []

    single = [{"id": 1, "title": "Only", "priority": 1, "created_at": "2026-01-01"}]
    result = sort_tasks(single, "priority", descending=True)
    assert result == single
    assert result is not single


def test_descending_order_for_all_supported_fields() -> None:
    tasks = [
        {
            "id": 1,
            "title": "Alpha",
            "priority": 1,
            "created_at": datetime(2026, 1, 1, 10, 0),
        },
        {
            "id": 2,
            "title": "Gamma",
            "priority": 3,
            "created_at": datetime(2026, 1, 3, 10, 0),
        },
        {
            "id": 3,
            "title": "Beta",
            "priority": 2,
            "created_at": datetime(2026, 1, 2, 10, 0),
        },
    ]

    assert [t["id"] for t in sort_tasks(tasks, "title", descending=True)] == [2, 3, 1]
    assert [t["id"] for t in sort_tasks(tasks, "priority", descending=True)] == [2, 3, 1]
    assert [t["id"] for t in sort_tasks(tasks, "created_at", descending=True)] == [2, 3, 1]


def test_input_preservation_with_nested_fields() -> None:
    tasks: list[dict[str, Any]] = [
        {
            "id": 1,
            "title": "Z",
            "priority": 2,
            "created_at": "2026-01-02",
            "tags": ["a"],
            "meta": {"owner": "alice", "steps": [1, 2]},
        },
        {
            "id": 2,
            "title": "A",
            "priority": 1,
            "created_at": "2026-01-01",
            "tags": ["b"],
            "meta": {"owner": "bob", "steps": [3]},
        },
    ]
    baseline = copy.deepcopy(tasks)

    sorted_result = sort_tasks(tasks, "title")

    assert [t["id"] for t in sorted_result] == [2, 1]
    assert tasks == baseline
    assert tasks[0]["meta"] == {"owner": "alice", "steps": [1, 2]}
    assert tasks[1]["tags"] == ["b"]


def test_missing_or_none_sort_values_raise_value_error() -> None:
    missing_key = [
        {"id": 1, "title": "Has priority", "priority": 1},
        {"id": 2, "title": "No priority"},
    ]
    none_value = [
        {"id": 1, "title": "Has priority", "priority": 1},
        {"id": 2, "title": "Null priority", "priority": None},
    ]

    with pytest.raises(ValueError):
        sort_tasks(missing_key, "priority")

    with pytest.raises(ValueError):
        sort_tasks(none_value, "priority")


def test_invalid_sort_values_and_unsupported_field_rejected() -> None:
    bool_priority = [{"id": 1, "title": "Task", "priority": True, "created_at": "2026-01-01"}]
    str_priority = [{"id": 1, "title": "Task", "priority": "high", "created_at": "2026-01-01"}]
    int_title = [{"id": 1, "title": 123, "priority": 1, "created_at": "2026-01-01"}]
    mixed_created_at = [
        {"id": 1, "title": "A", "priority": 1, "created_at": "2026-01-01"},
        {"id": 2, "title": "B", "priority": 2, "created_at": datetime(2026, 1, 2)},
    ]

    with pytest.raises(ValueError):
        sort_tasks(bool_priority, "priority")

    with pytest.raises(ValueError):
        sort_tasks(str_priority, "priority")

    with pytest.raises(ValueError):
        sort_tasks(int_title, "title")

    with pytest.raises(ValueError):
        sort_tasks(mixed_created_at, "created_at")

    with pytest.raises(ValueError):
        sort_tasks([], "unknown_field")


def test_datetime_comparability_and_aware_naive_mismatch() -> None:
    offset_plus_two = timezone(timedelta(hours=2))
    aware_tasks = [
        {
            "id": 1,
            "title": "UTC Later",
            "priority": 1,
            "created_at": datetime(2026, 2, 1, 12, 0, tzinfo=UTC),
        },
        {
            "id": 2,
            "title": "Offset Earlier",
            "priority": 1,
            "created_at": datetime(2026, 2, 1, 13, 0, tzinfo=offset_plus_two),
        },
    ]
    assert [t["id"] for t in sort_tasks(aware_tasks, "created_at")] == [2, 1]

    naive_tasks = [
        {"id": 1, "title": "Second", "priority": 1, "created_at": datetime(2026, 2, 2, 9, 0)},
        {"id": 2, "title": "First", "priority": 1, "created_at": datetime(2026, 2, 1, 9, 0)},
    ]
    assert [t["id"] for t in sort_tasks(naive_tasks, "created_at")] == [2, 1]

    mixed_naive_and_aware = [
        {"id": 1, "title": "Aware", "priority": 1, "created_at": datetime(2026, 2, 1, tzinfo=UTC)},
        {"id": 2, "title": "Naive", "priority": 1, "created_at": datetime(2026, 2, 2)},
    ]
    with pytest.raises(ValueError):
        sort_tasks(mixed_naive_and_aware, "created_at")
