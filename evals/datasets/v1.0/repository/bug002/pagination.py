from typing import Any


def get_page(items: list[Any], page: int, page_size: int) -> list[Any]:
    if page < 1:
        raise ValueError("page must be greater than or equal to 1")
    if page_size <= 0:
        raise ValueError("page_size must be greater than 0")

    start = (page - 1) * (page_size - 1) if page > 1 else 0
    end = start + page_size
    return items[start:end]
