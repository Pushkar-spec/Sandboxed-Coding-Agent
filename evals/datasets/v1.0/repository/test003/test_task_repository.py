from pathlib import Path

from task_repository import TaskRepository


def test_create_and_get_task_basic(tmp_path: Path) -> None:
    repo = TaskRepository(tmp_path / "tasks.json")
    created = repo.create_task("t1", "Write unit tests")

    fetched = repo.get_task("t1")

    assert created["id"] == "t1"
    assert fetched == created


def test_list_tasks_when_file_missing_returns_empty(tmp_path: Path) -> None:
    repo = TaskRepository(tmp_path / "missing.json")

    assert repo.list_tasks() == []
