import pytest
from retry_utils import retry_operation


def test_immediate_success_does_not_sleep() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    result = retry_operation(op, delay=0.5, sleep=sleeps.append)

    assert result == "ok"
    assert calls == 1
    assert sleeps == []


def test_retries_and_succeeds_on_later_attempt() -> None:
    sleeps: list[float] = []
    attempts = 0

    def op() -> int:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise TimeoutError("transient timeout")
        return 42

    result = retry_operation(op, max_attempts=3, delay=0.25, sleep=sleeps.append)

    assert result == 42
    assert attempts == 3
    assert sleeps == [0.25, 0.25]


def test_exhausted_retries_raises_final_exception() -> None:
    sleeps: list[float] = []
    errors = [ConnectionError("e1"), ConnectionError("e2"), ConnectionError("e3")]
    idx = 0

    def op() -> None:
        nonlocal idx
        err = errors[idx]
        idx += 1
        raise err

    with pytest.raises(ConnectionError) as exc_info:
        retry_operation(op, max_attempts=3, delay=1.5, sleep=sleeps.append)

    assert exc_info.value is errors[-1]
    assert sleeps == [1.5, 1.5]


def test_non_retryable_exception_propagates_without_retry() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> None:
        nonlocal calls
        calls += 1
        raise ValueError("permanent validation error")

    with pytest.raises(ValueError, match="permanent validation error"):
        retry_operation(op, max_attempts=4, delay=1.0, sleep=sleeps.append)

    assert calls == 1
    assert sleeps == []


def test_validates_configuration_before_calling_operation() -> None:
    calls = 0

    def op() -> str:
        nonlocal calls
        calls += 1
        return "never"

    with pytest.raises((TypeError, ValueError)):
        retry_operation(op, max_attempts=0, sleep=lambda _d: None)

    with pytest.raises((TypeError, ValueError)):
        retry_operation(op, delay=-1.0, sleep=lambda _d: None)

    assert calls == 0


def test_sleep_exception_propagates_without_retrying_operation() -> None:
    calls = 0

    def op() -> None:
        nonlocal calls
        calls += 1
        raise TimeoutError("transient")

    def broken_sleep(_delay: float) -> None:
        raise RuntimeError("sleep interrupted")

    with pytest.raises(RuntimeError, match="sleep interrupted"):
        retry_operation(op, max_attempts=3, delay=0.5, sleep=broken_sleep)

    assert calls == 1
