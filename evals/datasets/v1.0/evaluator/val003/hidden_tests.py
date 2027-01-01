import copy
from typing import Any

import pytest
from payload_validator import PayloadValidationError, ValidationErrorItem, validate_payload


def _base_payload() -> dict[str, Any]:
    return {
        "user": {
            "name": "Ravi Kumar",
            "email": "ravi.kumar@shop.co",
        },
        "order": {
            "items": [
                {"product_id": "item-1", "quantity": 1, "unit_price": 100},
                {"product_id": "item-2", "quantity": 3, "unit_price": 24.99},
            ],
            "payment": {
                "method": "upi",
                "transaction_id": "upi-456",
            },
        },
    }


def test_valid_upi_and_card_payloads_with_numeric_int_and_float_prices() -> None:
    payload = _base_payload()
    res = validate_payload(payload)
    assert res == payload

    payload["order"]["payment"] = {"method": "card", "transaction_id": "card-789"}
    res_card = validate_payload(payload)
    assert res_card == payload


def test_indexed_item_errors_report_exact_indices() -> None:
    payload = _base_payload()
    payload["order"]["items"][1]["unit_price"] = -5.0
    payload["order"]["items"][0]["product_id"] = "   "

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    fields = {err.field for err in exc_info.value.errors}
    assert "order.items[0].product_id" in fields
    assert "order.items[1].unit_price" in fields
    assert all(isinstance(err, ValidationErrorItem) for err in exc_info.value.errors)


def test_bool_and_non_finite_numeric_values_rejected() -> None:
    for bad_qty in (True, False, 1.5, 0, -1):
        payload = _base_payload()
        payload["order"]["items"][0]["quantity"] = bad_qty
        with pytest.raises(PayloadValidationError) as exc_info:
            validate_payload(payload)
        assert any(err.field == "order.items[0].quantity" for err in exc_info.value.errors)

    for bad_price in (True, False, 0, -0.01, float("nan"), float("inf"), float("-inf")):
        payload = _base_payload()
        payload["order"]["items"][1]["unit_price"] = bad_price
        with pytest.raises(PayloadValidationError) as exc_info:
            validate_payload(payload)
        assert any(err.field == "order.items[1].unit_price" for err in exc_info.value.errors)


def test_email_format_edge_cases_rejected() -> None:
    for bad_email in (
        "",
        "plainaddress",
        "@example.com",
        "user@localhost",
        "user@.example.com",
        "user@example.com.",
        "a@@example.com",
        "user\tname@example.com",
    ):
        payload = _base_payload()
        payload["user"]["email"] = bad_email
        with pytest.raises(PayloadValidationError) as exc_info:
            validate_payload(payload)
        assert any(err.field == "user.email" for err in exc_info.value.errors)


def test_unknown_fields_rejected_at_every_nested_level() -> None:
    payload = _base_payload()
    payload["user"]["role"] = "admin"
    payload["order"]["coupon"] = "SAVE10"
    payload["order"]["items"][0]["discount"] = 5
    payload["order"]["payment"]["currency"] = "INR"

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    fields = {err.field for err in exc_info.value.errors}
    assert {
        "user.role",
        "order.coupon",
        "order.items[0].discount",
        "order.payment.currency",
    }.issubset(fields)


def test_payment_method_and_transaction_id_rules() -> None:
    bad_method = _base_payload()
    bad_method["order"]["payment"] = {"method": "crypto", "transaction_id": "x"}
    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(bad_method)
    assert any(err.field == "order.payment.method" for err in exc_info.value.errors)

    blank_tx = _base_payload()
    blank_tx["order"]["payment"] = {"method": "card", "transaction_id": "   "}
    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(blank_tx)
    assert any(err.field == "order.payment.transaction_id" for err in exc_info.value.errors)

    cash_none_tx = _base_payload()
    cash_none_tx["order"]["payment"] = {"method": "cash", "transaction_id": None}
    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(cash_none_tx)
    assert any(err.field == "order.payment.transaction_id" for err in exc_info.value.errors)


def test_missing_required_and_wrong_container_types() -> None:
    bad_root: Any = ["not", "a", "dict"]
    with pytest.raises(PayloadValidationError) as root_exc:
        validate_payload(bad_root)
    assert any(err.field == "payload" for err in root_exc.value.errors)

    missing_sections: dict[str, Any] = {}
    with pytest.raises(PayloadValidationError) as sec_exc:
        validate_payload(missing_sections)
    sec_fields = {err.field for err in sec_exc.value.errors}
    assert {"user", "order"}.issubset(sec_fields)

    bad_item_entry: dict[str, Any] = _base_payload()
    bad_item_entry["order"]["items"] = ["not-a-dict"]
    bad_item_entry["user"]["name"] = "   "
    bad_item_entry["metadata"] = None
    with pytest.raises(PayloadValidationError) as item_exc:
        validate_payload(bad_item_entry)
    item_fields = {err.field for err in item_exc.value.errors}
    assert {"user.name", "order.items[0]", "metadata"}.issubset(item_fields)


def test_caller_mutations_after_validation_do_not_affect_returned_copy() -> None:
    payload = _base_payload()
    payload["metadata"] = {"nested": {"flag": True}}
    baseline = copy.deepcopy(payload)

    validated = validate_payload(payload)
    assert payload == baseline

    payload["metadata"]["nested"]["flag"] = False
    payload["order"]["items"].append({"product_id": "extra", "quantity": 1, "unit_price": 1.0})

    assert validated["metadata"]["nested"]["flag"] is True
    assert len(validated["order"]["items"]) == 2


def test_missing_nested_required_fields_reported_individually() -> None:
    missing_user_name = _base_payload()
    del missing_user_name["user"]["name"]
    with pytest.raises(PayloadValidationError) as exc1:
        validate_payload(missing_user_name)
    assert isinstance(exc1.value.errors, tuple)
    assert any(err.field == "user.name" for err in exc1.value.errors)

    missing_user_email = _base_payload()
    del missing_user_email["user"]["email"]
    with pytest.raises(PayloadValidationError) as exc2:
        validate_payload(missing_user_email)
    assert isinstance(exc2.value.errors, tuple)
    assert any(err.field == "user.email" for err in exc2.value.errors)

    missing_items = _base_payload()
    del missing_items["order"]["items"]
    with pytest.raises(PayloadValidationError) as exc3:
        validate_payload(missing_items)
    assert isinstance(exc3.value.errors, tuple)
    assert any(err.field == "order.items" for err in exc3.value.errors)

    missing_payment = _base_payload()
    del missing_payment["order"]["payment"]
    with pytest.raises(PayloadValidationError) as exc4:
        validate_payload(missing_payment)
    assert isinstance(exc4.value.errors, tuple)
    assert any(err.field == "order.payment" for err in exc4.value.errors)

    for item_key in ("product_id", "quantity", "unit_price"):
        payload = _base_payload()
        del payload["order"]["items"][0][item_key]
        with pytest.raises(PayloadValidationError) as exc_item:
            validate_payload(payload)
        assert isinstance(exc_item.value.errors, tuple)
        assert any(err.field == f"order.items[0].{item_key}" for err in exc_item.value.errors)


def test_comprehensive_error_aggregation_and_error_structure() -> None:
    payload: dict[str, Any] = {
        "user": {
            "name": "   ",
            "email": "not-an-email",
        },
        "order": {
            "items": [
                {"product_id": "item-1", "quantity": 0, "unit_price": 10.0},
                {"product_id": "item-2", "quantity": 2, "unit_price": -1.5},
            ],
            "payment": {
                "method": "card",
            },
        },
        "metadata": "invalid-metadata-type",
        "unexpected_field": True,
    }

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_payload(payload)

    errors = exc_info.value.errors
    assert isinstance(errors, tuple)
    assert len(errors) >= 6
    for err in errors:
        assert isinstance(err, ValidationErrorItem)
        assert isinstance(err.field, str) and bool(err.field.strip())
        assert isinstance(err.message, str) and bool(err.message.strip())

    fields = {err.field for err in errors}
    assert {
        "user.name",
        "user.email",
        "order.items[0].quantity",
        "order.items[1].unit_price",
        "order.payment.transaction_id",
        "metadata",
        "unexpected_field",
    }.issubset(fields)
