import copy

import pytest
from order_processor import (
    calculate_bulk_order,
    calculate_express_order,
    calculate_standard_order,
)


def test_standard_order_calculation() -> None:
    items = [
        {"name": "Notebook", "price": 12.5, "quantity": 2},
        {"name": "Pen", "price": 1.5, "quantity": 4},
    ]

    result = calculate_standard_order(items, discount_percent=10.0)

    assert result == {
        "subtotal": 31.0,
        "discount_amount": 3.1,
        "total": 27.9,
    }


def test_express_order_adds_fee_and_handles_empty_order() -> None:
    items = [{"name": "Keyboard", "price": 100.0, "quantity": 1}]

    non_empty = calculate_express_order(items, discount_percent=20.0, express_fee=12.5)
    empty = calculate_express_order([], discount_percent=20.0, express_fee=12.5)

    assert non_empty == {
        "subtotal": 100.0,
        "discount_amount": 20.0,
        "express_fee": 12.5,
        "total": 92.5,
    }
    assert empty == {
        "subtotal": 0.0,
        "discount_amount": 0.0,
        "express_fee": 0.0,
        "total": 0.0,
    }


def test_bulk_order_bonus_discount_and_cap() -> None:
    items = [{"name": "Cable", "price": 5.0, "quantity": 10}]

    normal_bulk = calculate_bulk_order(items, discount_percent=10.0)
    capped_bulk = calculate_bulk_order(items, discount_percent=98.0)

    assert normal_bulk == {
        "subtotal": 50.0,
        "discount_percent": 15.0,
        "discount_amount": 7.5,
        "total": 42.5,
    }
    assert capped_bulk == {
        "subtotal": 50.0,
        "discount_percent": 100.0,
        "discount_amount": 50.0,
        "total": 0.0,
    }


def test_empty_orders_across_standard_and_bulk() -> None:
    assert calculate_standard_order([], discount_percent=15.0) == {
        "subtotal": 0.0,
        "discount_amount": 0.0,
        "total": 0.0,
    }
    assert calculate_bulk_order([], discount_percent=15.0) == {
        "subtotal": 0.0,
        "discount_percent": 15.0,
        "discount_amount": 0.0,
        "total": 0.0,
    }


def test_invalid_inputs_raise_value_error() -> None:
    valid_items = [{"price": 10.0, "quantity": 1}]

    with pytest.raises(ValueError):
        calculate_standard_order(valid_items, discount_percent=120.0)

    with pytest.raises(ValueError):
        calculate_express_order(valid_items, express_fee=-1.0)

    with pytest.raises(ValueError):
        calculate_bulk_order([{"price": 10.0, "quantity": 0}])


def test_input_items_are_not_mutated() -> None:
    items = [
        {"name": "Mouse", "price": 25.0, "quantity": 2, "tags": ["office"]},
    ]
    baseline = copy.deepcopy(items)

    calculate_standard_order(items, discount_percent=5.0)
    calculate_express_order(items, discount_percent=5.0)
    calculate_bulk_order(items, discount_percent=5.0)

    assert items == baseline
