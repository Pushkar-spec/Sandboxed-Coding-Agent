import json
from pathlib import Path
from typing import Any

import pytest
from json_loader import JSONFileError, load_json_file


def test_loads_valid_json_dictionary(tmp_path: Path) -> None:
    path = tmp_path / "valid.json"
    path.write_text('{"service": "auth", "enabled": true, "retries": 3}', encoding="utf-8")

    data = load_json_file(str(path))

    assert data == {"service": "auth", "enabled": True, "retries": 3}


def test_loads_nested_dictionaries_and_lists(tmp_path: Path) -> None:
    path = tmp_path / "nested.json"
    payload: dict[str, Any] = {
        "database": {"host": "10.0.0.1", "ports": [5432, 5433]},
        "features": [{"name": "audit", "active": False}, {"name": "cache", "active": True}],
        "nullable": None,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = load_json_file(str(path))

    assert loaded == payload


def test_empty_and_whitespace_only_files_raise_json_file_error(tmp_path: Path) -> None:
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(JSONFileError) as empty_exc:
        load_json_file(str(empty))
    assert isinstance(empty_exc.value.__cause__, json.JSONDecodeError)

    blank = tmp_path / "blank.json"
    blank.write_text("   \n\t  ", encoding="utf-8")
    with pytest.raises(JSONFileError) as blank_exc:
        load_json_file(str(blank))
    assert isinstance(blank_exc.value.__cause__, json.JSONDecodeError)


def test_malformed_json_raises_json_file_error_with_chained_cause(tmp_path: Path) -> None:
    malformed = tmp_path / "broken.json"
    malformed.write_text('{"a": 1, "b": [1, 2', encoding="utf-8")

    with pytest.raises(JSONFileError) as exc_info:
        load_json_file(str(malformed))

    assert isinstance(exc_info.value.__cause__, json.JSONDecodeError)


def test_missing_file_raises_file_not_found_directly(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.json"

    with pytest.raises(FileNotFoundError) as exc_info:
        load_json_file(str(missing))

    assert not isinstance(exc_info.value, JSONFileError)


def test_invalid_utf8_raises_json_file_error_with_chained_cause(tmp_path: Path) -> None:
    corrupt = tmp_path / "latin.json"
    corrupt.write_bytes(b'{"name": "\x80\xff\xfe"}')

    with pytest.raises(JSONFileError) as exc_info:
        load_json_file(str(corrupt))

    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


@pytest.mark.parametrize(
    "raw_json",
    [
        "[1, 2, 3]",
        '"plain string"',
        "42",
        "3.14",
        "true",
        "false",
        "null",
    ],
)
def test_non_dictionary_json_roots_raise_json_file_error(tmp_path: Path, raw_json: str) -> None:
    target = tmp_path / "root.json"
    target.write_text(raw_json, encoding="utf-8")

    with pytest.raises(JSONFileError):
        load_json_file(str(target))


def test_invalid_path_types_and_source_file_immutability(tmp_path: Path) -> None:
    for bad_type in (None, 123, True, ["config.json"]):
        with pytest.raises(TypeError):
            load_json_file(bad_type)  # type: ignore[arg-type]

    for blank_path in ("", "   "):
        with pytest.raises(ValueError):
            load_json_file(blank_path)

    valid_file = tmp_path / "immutable.json"
    raw_bytes = b'{"alpha": 1, "beta": [2, 3]}\n'
    valid_file.write_bytes(raw_bytes)
    assert load_json_file(str(valid_file)) == {"alpha": 1, "beta": [2, 3]}
    assert valid_file.read_bytes() == raw_bytes

    non_dict_file = tmp_path / "immutable_array.json"
    array_bytes = b"[1, 2, 3]\n"
    non_dict_file.write_bytes(array_bytes)
    with pytest.raises(JSONFileError):
        load_json_file(str(non_dict_file))
    assert non_dict_file.read_bytes() == array_bytes
