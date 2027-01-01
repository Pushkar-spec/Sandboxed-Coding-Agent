import copy
from collections.abc import Callable
from typing import Any

import pytest
from notification_dispatcher import (
    DeliveryError,
    NotificationDispatcher,
    NotificationValidationError,
    UnsupportedChannelError,
)


def test_channel_names_normalized_for_case_and_whitespace() -> None:
    dispatcher = NotificationDispatcher()

    email = dispatcher.dispatch(
        {"channel": "  EMAIL ", "recipient": " user@example.com ", "message": "Hello"}
    )
    sms = dispatcher.dispatch({"channel": "Sms", "recipient": " +1 555 234 5678 ", "message": "Hi"})
    push = dispatcher.dispatch(
        {"channel": " PuSh ", "recipient": " token_987654 ", "message": "Alert"}
    )

    assert [email["channel"], sms["channel"], push["channel"]] == ["email", "sms", "push"]
    assert email["recipient"] == "user@example.com"


def test_email_validation_rules_and_default_subject() -> None:
    dispatcher = NotificationDispatcher()

    default_res = dispatcher.dispatch(
        {"channel": "email", "recipient": "a@b.co", "message": "Body"}
    )
    custom_res = dispatcher.dispatch(
        {
            "channel": "email",
            "recipient": "a@b.co",
            "message": "Body",
            "subject": " Invoice Ready ",
        }
    )

    assert default_res["result"]["subject"] == "Notification"
    assert custom_res["result"]["subject"] == "Invoice Ready"

    for bad_email in ("plain", "@example.com", "a@localhost", "a@.example.com", "a@example.com."):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "email", "recipient": bad_email, "message": "Body"})

    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch(
            {"channel": "email", "recipient": "a@b.co", "message": "Body", "subject": "   "}
        )


def test_sms_validation_and_length_boundary() -> None:
    dispatcher = NotificationDispatcher()

    exact_160 = "x" * 160
    ok = dispatcher.dispatch({"channel": "sms", "recipient": "1234567", "message": exact_160})
    assert ok["status"] == "sent"

    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch({"channel": "sms", "recipient": "1234567", "message": "x" * 161})

    for bad_phone in ("123456", "1234567890123456", "555-abc-1234", "+"):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "sms", "recipient": bad_phone, "message": "Hi"})


def test_push_validation_rules_and_default_title() -> None:
    dispatcher = NotificationDispatcher()

    default_push = dispatcher.dispatch(
        {"channel": "push", "recipient": "12345678", "message": "Ping"}
    )
    assert default_push["result"]["title"] == "Alert"

    for bad_token in ("short", "bad token 1234", ""):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "push", "recipient": bad_token, "message": "Ping"})

    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch(
            {"channel": "push", "recipient": "12345678", "message": "Ping", "title": ""}
        )


def test_mutating_caller_handlers_and_notification_inputs_prevented() -> None:
    def email_handler(payload: dict[str, Any]) -> dict[str, Any]:
        payload["message"] = "mutated-by-handler"
        payload["meta"]["nested"] = "changed"
        return {"echo_recipient": payload["recipient"]}

    handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {"EMAIL": email_handler}
    dispatcher = NotificationDispatcher(handlers=handlers)
    handlers["email"] = lambda _p: {"echo_recipient": "replaced"}

    notification = {
        "channel": "email",
        "recipient": "user@example.com",
        "message": "Original",
        "meta": {"nested": "intact"},
    }
    baseline = copy.deepcopy(notification)

    result = dispatcher.dispatch(notification)

    assert notification == baseline
    assert result["result"] == {"echo_recipient": "user@example.com"}


def test_delivery_history_returns_independent_copy_and_skips_failures() -> None:
    def fail_on_sms(_payload: dict[str, Any]) -> dict[str, Any]:
        raise TimeoutError("Gateway timed out")

    dispatcher = NotificationDispatcher(handlers={"sms": fail_on_sms})
    dispatcher.dispatch({"channel": "email", "recipient": "user@example.com", "message": "First"})

    with pytest.raises(DeliveryError):
        dispatcher.dispatch({"channel": "sms", "recipient": "5551234567", "message": "Second"})

    dispatcher.dispatch({"channel": "push", "recipient": "device-token-abc", "message": "Third"})

    history = dispatcher.get_delivery_history()
    assert len(history) == 2
    assert [entry["sequence"] for entry in history] == [1, 2]

    history[0]["status"] = "tampered"
    history.append({"fake": True})
    fresh_history = dispatcher.get_delivery_history()
    assert len(fresh_history) == 2
    assert fresh_history[0]["status"] == "sent"


def test_non_dict_handler_return_raises_delivery_error() -> None:
    def bad_handler(_payload: dict[str, Any]) -> object:
        return "not-a-dict"

    dispatcher = NotificationDispatcher(handlers={"push": bad_handler})  # type: ignore[dict-item]

    with pytest.raises(DeliveryError):
        dispatcher.dispatch({"channel": "push", "recipient": "device_12345", "message": "Ping"})


def test_constructor_and_batch_reject_invalid_inputs() -> None:
    bad_handlers: Any = {"": lambda _p: {}}
    with pytest.raises(NotificationValidationError):
        NotificationDispatcher(handlers=bad_handlers)

    non_callable: Any = {"email": "not-callable"}
    with pytest.raises(NotificationValidationError):
        NotificationDispatcher(handlers=non_callable)

    dispatcher = NotificationDispatcher()
    bad_batch: Any = "not-a-sequence"
    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch_batch(bad_batch)

    bad_payload: Any = "not-a-dict"
    with pytest.raises(NotificationValidationError):
        dispatcher.dispatch(bad_payload)


def test_batch_stops_on_error_preserving_prior_ordered_deliveries() -> None:
    events: list[str] = []

    def track(label: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def _send(payload: dict[str, Any]) -> dict[str, Any]:
            events.append(f"{label}:{payload['recipient']}")
            return {"ok": True}

        return _send

    dispatcher = NotificationDispatcher(handlers={"email": track("email"), "sms": track("sms")})

    with pytest.raises(UnsupportedChannelError):
        dispatcher.dispatch_batch(
            [
                {"channel": "email", "recipient": "one@example.com", "message": "A"},
                {"channel": "sms", "recipient": "5559990000", "message": "B"},
                {"channel": "pigeon", "recipient": "loft-1", "message": "C"},
                {"channel": "email", "recipient": "two@example.com", "message": "D"},
            ]
        )

    assert events == ["email:one@example.com", "sms:5559990000"]
    history = dispatcher.get_delivery_history()
    assert [entry["channel"] for entry in history] == ["email", "sms"]


def test_sms_rejects_non_ascii_unicode_digits() -> None:
    dispatcher = NotificationDispatcher()

    for bad_phone in (
        "٠١٢٣٤٥٦",
        "+٠١٢-٣٤٥-٦٧٨٩",
        "０１２３４５６",
        "+１２３４５６７８",
    ):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "sms", "recipient": bad_phone, "message": "OTP"})


def test_email_rejects_tabs_newlines_and_whitespace() -> None:
    dispatcher = NotificationDispatcher()

    for bad_email in (
        "first\tlast@example.com",
        "first\nlast@example.com",
        "first@exa\tmple.com",
        "first@exa\rmple.com",
        "first\vlast@example.com",
    ):
        with pytest.raises(NotificationValidationError):
            dispatcher.dispatch({"channel": "email", "recipient": bad_email, "message": "Body"})
