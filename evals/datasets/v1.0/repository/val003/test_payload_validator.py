import copy
from typing import Any

import pytest
from payload_validator import PayloadValidationError, validate_payload


def _valid_payload() -> dict[str, Any]:
    return {
        "user": {
            "name": "Asha Rao",
            "email": "asha@example.com",
        },
        "order": {
            "items": [
                {"product_id": "sku-1", "quantity": 2, "unit_price": 19.5},
            ],
            "payment": {
                "method": "card",
                "transaction_id": "tx-98765",
            },
        },
        "metadata": {"source": "web"},
    }


def test_valid_payload_returns_independent_copy() -> None:
    raw = _valid_payload()
    baseline = copy.deepcopy(raw)

    validated = validate_payload(raw)

    assert validated == raw
    assert validated is not raw
    assert raw == baseline

    validated["order"]["items"][0]["quantity"] = 99
    assert raw["order"]["items"][0]["quantity"] == 2


def test_cash_payment_omits_transaction_id_and_metadata_is_optional() -> None:
    payload = _valid_payload()
    del payload["metadata"]
    payload["order"]["payment"] = {"method": "cash"}

    validated = validate_payload(payload)

    assert validated == payload


def test_collects_multiple_independent_errors_in_single_pass() -> None:
    payload = _valid_payload()
    payload["user"]["email"] = "invalid-email"
    payload["order"]["items"][0]["quantity"] = 0
    payload["order"]["payment"] = {"method": "upi"}

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    fields = {err.field for err in exc_info.value.errors}
    assert "user.email" in fields
    assert "order.items[0].quantity" in fields
    assert "order.payment.transaction_id" in fields
    assert all(err.message.strip() for err in exc_info.value.errors)


def test_cash_payment_rejects_transaction_id() -> None:
    payload = _valid_payload()
    payload["order"]["payment"] = {"method": "cash", "transaction_id": "tx-123"}

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    fields = {err.field for err in exc_info.value.errors}
    assert "order.payment.transaction_id" in fields


def test_unknown_fields_and_invalid_numeric_types_rejected() -> None:
    payload = _valid_payload()
    payload["extra_top"] = 1
    payload["order"]["items"][0]["unit_price"] = True

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    fields = {err.field for err in exc_info.value.errors}
    assert "extra_top" in fields
    assert "order.items[0].unit_price" in fields


def test_empty_items_and_bad_container_types_rejected() -> None:
    payload = _valid_payload()
    payload["order"]["items"] = []
    payload["metadata"] = ["not", "a", "dict"]

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    fields = {err.field for err in exc_info.value.errors}
    assert "order.items" in fields
    assert "metadata" in fields
