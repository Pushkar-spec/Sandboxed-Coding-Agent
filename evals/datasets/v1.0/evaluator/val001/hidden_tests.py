from typing import Any

from username_validator import validate_username


def test_minimum_and_maximum_valid_lengths() -> None:
    assert validate_username("a_9") is True
    max_len_name = "Z_" + "0123456789abcdef" + "a9"
    assert len(max_len_name) == 20
    assert validate_username(max_len_name) is True


def test_one_below_and_above_length_limits() -> None:
    assert validate_username("a") is False
    assert validate_username("a1") is False
    assert validate_username("a" + "0" * 20) is False


def test_boundary_character_failures() -> None:
    assert validate_username("___") is False
    assert validate_username("0user") is False
    assert validate_username("user_1_") is False
    assert validate_username("Z_9") is True


def test_internal_and_unicode_whitespace_rejected() -> None:
    for bad in ("ab cd", "ab\tcd", "ab\ncd", "ab\rcd", "ab\u00a0cd", "\talice"):
        assert validate_username(bad) is False


def test_unicode_homoglyphs_and_combining_marks_not_normalized() -> None:
    for bad in ("ａｌｉｃｅ", "аlice", "cafe\u0301", "user\u200b1", "user_０"):
        assert validate_username(bad) is False


def test_non_string_types_never_raise_and_return_bool_false() -> None:
    bad_values: list[Any] = [None, 0, -1, 3.14, True, object(), ("alice",), b"alice_1"]
    for value in bad_values:
        result = validate_username(value)
        assert type(result) is bool
        assert result is False


def test_ascii_punctuation_and_symbols_rejected() -> None:
    for bad in ("user@host", "user$1", "user/1", "user+1", "user!1", "user:1"):
        assert validate_username(bad) is False
