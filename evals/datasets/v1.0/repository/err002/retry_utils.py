from __future__ import annotations

from collections.abc import Callable
from typing import Any


def retry_operation[T](
    operation: Callable[[], T],
    max_attempts: int = 3,
    retry_on: tuple[type[BaseException], ...] = (TimeoutError, ConnectionError),
    delay: int | float = 1.0,
    sleep: Callable[[float], Any] | None = None,
) -> T:
    """Execute ``operation`` with bounded retries on ``retry_on`` exceptions."""

    raise NotImplementedError("retry_operation is not implemented yet.")
