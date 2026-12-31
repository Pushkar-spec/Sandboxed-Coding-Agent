import pytest
from pagination import get_page


def test_different_collection_and_page_sizes() -> None:
    items = list(range(1, 16))
    assert get_page(items, 1, 4) == [1, 2, 3, 4]
    assert get_page(items, 2, 4) == [5, 6, 7, 8]
    assert get_page(items, 3, 4) == [9, 10, 11, 12]
    assert get_page(items, 4, 4) == [13, 14, 15]
    assert get_page(items, 5, 4) == []


def test_single_element_collection() -> None:
    assert get_page(["only"], 1, 1) == ["only"]
    assert get_page(["only"], 2, 1) == []
    assert get_page(["only"], 1, 5) == ["only"]


def test_page_size_larger_than_collection() -> None:
    items = ["a", "b", "c"]
    assert get_page(items, 1, 10) == ["a", "b", "c"]
    assert get_page(items, 2, 10) == []


def test_exact_page_boundaries() -> None:
    items = [10, 20, 30, 40, 50, 60]
    assert get_page(items, 1, 3) == [10, 20, 30]
    assert get_page(items, 2, 3) == [40, 50, 60]
    assert get_page(items, 3, 3) == []


def test_non_divisible_collection_lengths() -> None:
    items = [10, 20, 30, 40, 50, 60, 70]
    assert get_page(items, 1, 3) == [10, 20, 30]
    assert get_page(items, 2, 3) == [40, 50, 60]
    assert get_page(items, 3, 3) == [70]


def test_consecutive_pages_no_duplicates_or_missing_records() -> None:
    for total in (1, 5, 7, 10, 13):
        items = list(range(total))
        for page_size in (1, 2, 3, 4):
            combined: list[int] = []
            max_pages = total + 2
            for page in range(1, max_pages + 1):
                chunk = get_page(items, page, page_size)
                if not chunk:
                    break
                combined.extend(chunk)
            else:
                pytest.fail(
                    f"Pagination exceeded {max_pages} pages for total={total}, "
                    f"page_size={page_size}."
                )
            assert combined == items


def test_input_collection_remains_unchanged() -> None:
    original = [1, 2, 3, 4, 5, 6]
    snapshot = list(original)

    first = get_page(original, 1, 2)
    first.append(999)
    _ = get_page(original, 2, 2)

    assert original == snapshot
