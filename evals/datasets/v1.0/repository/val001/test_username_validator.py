from typing import Any

from username_validator import validate_username


def test_valid_usernames_accepted() -> None:
    assert validate_username("abc") is True
    assert validate_username("User_123") is True
    assert validate_username("a" + "b0_" * 6 + "z") is True  # length 20


def test_length_limits_rejected() -> None:
    assert validate_username("") is False
    assert validate_username("ab") is False
    assert validate_username("a" * 21) is False


def test_start_and_end_character_boundaries() -> None:
    assert validate_username("1abc") is False
    assert validate_username("_abc") is False
    assert validate_username("abc_") is False
    assert validate_username("a_1") is True


def test_whitespace_and_special_characters_rejected() -> None:
    assert validate_username(" alice") is False
    assert validate_username("alice ") is False
    assert validate_username("alice\n") is False
    assert validate_username("alice-bob") is False
    assert validate_username("alice.bob") is False


def test_unicode_letters_and_digits_rejected() -> None:
    assert validate_username("álice") is False
    assert validate_username("user_١") is False
    assert validate_username("ａｂｃ") is False
    assert validate_username("αβγ") is False


def test_non_string_inputs_return_false_without_raising() -> None:
    bad_inputs: list[Any] = [None, 123, True, False, ["alice"], b"alice", {"name": "alice"}]
    for bad in bad_inputs:
        assert validate_username(bad) is False
