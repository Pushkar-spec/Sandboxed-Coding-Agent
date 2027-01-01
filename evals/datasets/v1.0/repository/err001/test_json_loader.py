from pathlib import Path

import pytest
from json_loader import JSONFileError, load_json_file


def test_loads_valid_json_dictionary(tmp_path: Path) -> None:
    target = tmp_path / "config.json"
    target.write_text('{"host": "localhost", "port": 8080}', encoding="utf-8")

    result = load_json_file(str(target))

    assert result == {"host": "localhost", "port": 8080}


def test_missing_file_raises_file_not_found_error(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):
        load_json_file(str(missing))


def test_empty_and_malformed_json_raise_json_file_error_with_cause(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.json"
    empty_file.write_text("", encoding="utf-8")
    with pytest.raises(JSONFileError) as empty_exc:
        load_json_file(str(empty_file))
    assert empty_exc.value.__cause__ is not None

    bad_file = tmp_path / "bad.json"
    bad_file.write_text('{"unclosed": ', encoding="utf-8")
    with pytest.raises(JSONFileError) as bad_exc:
        load_json_file(str(bad_file))
    assert bad_exc.value.__cause__ is not None


def test_invalid_utf8_raises_json_file_error_with_cause(tmp_path: Path) -> None:
    binary_file = tmp_path / "invalid_utf8.json"
    binary_file.write_bytes(b"\xff\xfe\x00\x01")

    with pytest.raises(JSONFileError) as exc_info:
        load_json_file(str(binary_file))

    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


def test_non_dict_json_roots_raise_json_file_error(tmp_path: Path) -> None:
    array_file = tmp_path / "list.json"
    array_file.write_text("[1, 2, 3]", encoding="utf-8")

    with pytest.raises(JSONFileError):
        load_json_file(str(array_file))
