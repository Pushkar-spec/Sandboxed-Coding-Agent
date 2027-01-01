import time
from typing import Any

import pytest
from retry_utils import retry_operation


class TransientServiceError(Exception):
    pass


class TransientSubError(TransientServiceError):
    pass


def test_immediate_success_invokes_operation_once_and_never_sleeps() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> dict[str, int]:
        nonlocal calls
        calls += 1
        return {"count": 1}

    result = retry_operation(op, max_attempts=4, delay=2.0, sleep=sleeps.append)

    assert result == {"count": 1}
    assert calls == 1
    assert sleeps == []


def test_succeeds_after_multiple_retryable_failures_with_exact_sleep_calls() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> str:
        nonlocal calls
        calls += 1
        if calls < 4:
            raise TimeoutError(f"attempt {calls}")
        return "recovered"

    result = retry_operation(op, max_attempts=5, delay=0.75, sleep=sleeps.append)

    assert result == "recovered"
    assert calls == 4
    assert sleeps == [0.75, 0.75, 0.75]


def test_exhausted_retries_reraises_final_exception_instance() -> None:
    sleeps: list[float] = []
    raised = [
        ConnectionError("fail-1"),
        ConnectionError("fail-2"),
        ConnectionError("fail-3"),
    ]
    calls = 0

    def op() -> None:
        nonlocal calls
        err = raised[calls]
        calls += 1
        raise err

    with pytest.raises(ConnectionError) as exc_info:
        retry_operation(op, max_attempts=3, delay=0.5, sleep=sleeps.append)

    assert exc_info.value is raised[-1]
    assert calls == 3
    assert sleeps == [0.5, 0.5]


def test_non_retryable_exception_stops_immediately_without_sleeping() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> None:
        nonlocal calls
        calls += 1
        raise KeyError("missing config")

    with pytest.raises(KeyError):
        retry_operation(
            op,
            max_attempts=4,
            retry_on=(TimeoutError, ConnectionError),
            delay=1.0,
            sleep=sleeps.append,
        )

    assert calls == 1
    assert sleeps == []


def test_custom_retry_exception_types_and_subclasses_supported() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TransientSubError("rate limited")
        return "done"

    result = retry_operation(
        op,
        max_attempts=2,
        retry_on=(TransientServiceError,),
        delay=0.1,
        sleep=sleeps.append,
    )

    assert result == "done"
    assert calls == 2
    assert sleeps == [0.1]


def test_max_attempts_one_executes_once_and_never_sleeps() -> None:
    sleeps: list[float] = []
    calls = 0
    err = TimeoutError("single-shot timeout")

    def op() -> None:
        nonlocal calls
        calls += 1
        raise err

    with pytest.raises(TimeoutError) as exc_info:
        retry_operation(op, max_attempts=1, delay=5.0, sleep=sleeps.append)

    assert exc_info.value is err
    assert calls == 1
    assert sleeps == []


def test_retry_succeeds_on_exact_final_attempt_with_expected_sleeps() -> None:
    sleeps: list[float] = []
    calls = 0

    def op() -> int:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ConnectionError("retrying")
        return 99

    result = retry_operation(op, max_attempts=3, delay=1, sleep=sleeps.append)

    assert result == 99
    assert calls == 3
    assert sleeps == [1, 1]


def test_default_time_sleep_used_when_sleep_is_none_and_zero_delay_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded_default_sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", recorded_default_sleeps.append)

    calls = 0

    def op_default() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError("once")
        return "ok-default"

    assert retry_operation(op_default, max_attempts=2, delay=0.25) == "ok-default"
    assert recorded_default_sleeps == [0.25]

    zero_sleeps: list[float] = []
    zero_calls = 0

    def op_zero() -> str:
        nonlocal zero_calls
        zero_calls += 1
        if zero_calls == 1:
            raise ConnectionError("once")
        return "ok-zero"

    assert retry_operation(op_zero, max_attempts=2, delay=0, sleep=zero_sleeps.append) == "ok-zero"
    assert zero_sleeps == [0]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_attempts": 0},
        {"max_attempts": -2},
        {"max_attempts": True},
        {"max_attempts": False},
        {"max_attempts": 1.5},
        {"max_attempts": "3"},
        {"retry_on": ()},
        {"retry_on": [TimeoutError]},
        {"retry_on": TimeoutError},
        {"retry_on": (TimeoutError(),)},
        {"retry_on": (int,)},
        {"retry_on": ("TimeoutError",)},
        {"delay": -0.1},
        {"delay": True},
        {"delay": False},
        {"delay": float("nan")},
        {"delay": float("inf")},
        {"delay": float("-inf")},
        {"delay": "1.0"},
        {"sleep": "not_callable"},
    ],
)
def test_invalid_configuration_rejected_before_operation_invocation(
    kwargs: dict[str, Any],
) -> None:
    calls = 0

    def op() -> str:
        nonlocal calls
        calls += 1
        return "never"

    params: dict[str, Any] = {"sleep": lambda _d: None}
    params.update(kwargs)

    with pytest.raises((TypeError, ValueError)):
        retry_operation(op, **params)

    assert calls == 0


def test_non_callable_operation_and_sleep_exceptions_handled_properly() -> None:
    with pytest.raises((TypeError, ValueError)):
        retry_operation("not_callable", sleep=lambda _d: None)  # type: ignore[arg-type]

    calls = 0

    def op() -> None:
        nonlocal calls
        calls += 1
        raise TimeoutError("transient")

    sleep_err = OSError("sleep aborted")

    def failing_sleep(_delay: float) -> None:
        raise sleep_err

    with pytest.raises(OSError) as exc_info:
        retry_operation(op, max_attempts=4, delay=0.5, sleep=failing_sleep)

    assert exc_info.value is sleep_err
    assert calls == 1
