import pytest
from pagination import get_page


def test_first_page() -> None:
    assert get_page([1, 2, 3, 4, 5], 1, 2) == [1, 2]


def test_second_page() -> None:
    assert get_page([1, 2, 3, 4, 5], 2, 2) == [3, 4]


def test_last_page() -> None:
    assert get_page([1, 2, 3, 4, 5], 3, 2) == [5]


def test_page_beyond_available_records() -> None:
    assert get_page([1, 2, 3, 4], 3, 2) == []


def test_empty_input() -> None:
    assert get_page([], 1, 3) == []


def test_invalid_page_number() -> None:
    with pytest.raises(ValueError):
        get_page([1, 2, 3], 0, 2)

    with pytest.raises(ValueError):
        get_page([1, 2, 3], -1, 2)


def test_invalid_page_size() -> None:
    with pytest.raises(ValueError):
        get_page([1, 2, 3], 1, 0)

    with pytest.raises(ValueError):
        get_page([1, 2, 3], 1, -3)
