from collections.abc import Callable
from typing import Any

import pytest
from notification_dispatcher import (
    DeliveryError,
    NotificationDispatcher,
    NotificationValidationError,
    UnsupportedChannelError,
)


def test_dispatch_default_email_sms_and_push_channels() -> None:
    dispatcher = NotificationDispatcher()

    email = dispatcher.dispatch(
        {"channel": "email", "recipient": "user@example.com", "message": "Welcome"}
    )
    sms = dispatcher.dispatch(
        {"channel": "sms", "recipient": "+1-555-010-2000", "message": "Code 1234"}
    )
    push = dispatcher.dispatch(
        {"channel": "push", "recipient": "device-token-1234", "message": "New update"}
    )

    assert email["status"] == "sent"
    assert email["channel"] == "email"
    assert email["sequence"] == 1
    assert sms["channel"] == "sms"
    assert sms["sequence"] == 2
    assert push["channel"] == "push"
    assert push["sequence"] == 3


def test_dispatch_batch_preserves_delivery_ordering() -> None:
    seen: list[str] = []

    def make_handler(name: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def _send(payload: dict[str, Any]) -> dict[str, Any]:
            seen.append(f"{name}:{payload['recipient']}")
            return {"handled_by": name}

        return _send

    dispatcher = NotificationDispatcher(
        handlers={
            "email": make_handler("email"),
            "sms": make_handler("sms"),
            "push": make_handler("push"),
        }
    )

    results = dispatcher.dispatch_batch(
        [
            {"channel": "push", "recipient": "dev-abcdef01", "message": "First"},
            {"channel": "email", "recipient": "a@example.org", "message": "Second"},
            {"channel": "sms", "recipient": "5551234567", "message": "Third"},
        ]
    )

    assert seen == ["push:dev-abcdef01", "email:a@example.org", "sms:5551234567"]
    assert [r["sequence"] for r in results] == [1, 2, 3]


def test_unknown_channel_and_validation_errors() -> None:
    dispatcher = NotificationDispatcher()

    with pytest.raises(UnsupportedChannelError):
        dispatcher.dispatch({"channel": "fax", "recipient": "123", "message": "Hi"})

    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch({"channel": "email", "recipient": "bad-email", "message": "Hi"})

    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch({"channel": "sms", "recipient": "123", "message": "Hi"})


def test_injected_handler_failure_raises_delivery_error() -> None:
    def failing_email(_payload: dict[str, Any]) -> dict[str, Any]:
        raise ConnectionError("SMTP unavailable")

    dispatcher = NotificationDispatcher(handlers={"email": failing_email})

    with pytest.raises(DeliveryError):
        dispatcher.dispatch(
            {"channel": "email", "recipient": "user@example.com", "message": "Hello"}
        )

    assert dispatcher.get_delivery_history() == []


def test_independent_dispatcher_instances_do_not_share_state() -> None:
    first = NotificationDispatcher(handlers={"email": lambda _p: {"gateway": "primary"}})
    second = NotificationDispatcher()

    res_one = first.dispatch({"channel": "email", "recipient": "one@example.com", "message": "One"})
    res_two = second.dispatch(
        {"channel": "email", "recipient": "two@example.com", "message": "Two"}
    )

    assert res_one["result"] == {"gateway": "primary"}
    assert res_two["result"]["provider"] == "email_gateway"
    assert len(first.get_delivery_history()) == 1
    assert len(second.get_delivery_history()) == 1
    assert first.get_delivery_history()[0]["recipient"] == "one@example.com"
    assert second.get_delivery_history()[0]["recipient"] == "two@example.com"


def test_sms_rejects_non_ascii_digits_and_email_rejects_whitespace() -> None:
    dispatcher = NotificationDispatcher()

    for bad_phone in ("٠١٢٣٤٥٦", "０１２３４５６"):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "sms", "recipient": bad_phone, "message": "Code"})

    for bad_email in ("user\tname@example.com", "user\nname@example.com"):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "email", "recipient": bad_email, "message": "Hi"})
