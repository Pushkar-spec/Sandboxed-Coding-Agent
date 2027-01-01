import copy
from typing import Any

import pytest
from order_processor import (
    calculate_bulk_order,
    calculate_express_order,
    calculate_standard_order,
)


def test_rounding_precision_on_fractional_prices_and_discounts() -> None:
    items = [
        {"price": 19.995, "quantity": 1},
        {"price": 3.333, "quantity": 3},
    ]

    standard = calculate_standard_order(items, discount_percent=12.5)
    express = calculate_express_order(items, discount_percent=12.5, express_fee=7.777)

    assert standard == {
        "subtotal": 29.99,
        "discount_amount": 3.75,
        "total": 26.24,
    }
    assert express == {
        "subtotal": 29.99,
        "discount_amount": 3.75,
        "express_fee": 7.78,
        "total": 34.02,
    }


def test_zero_and_hundred_percent_discounts() -> None:
    items = [{"price": 40, "quantity": 2}]

    assert calculate_standard_order(items, discount_percent=0) == {
        "subtotal": 80.0,
        "discount_amount": 0.0,
        "total": 80.0,
    }
    assert calculate_standard_order(items, discount_percent=100) == {
        "subtotal": 80.0,
        "discount_amount": 80.0,
        "total": 0.0,
    }
    assert calculate_express_order(items, discount_percent=100, express_fee=10.0) == {
        "subtotal": 80.0,
        "discount_amount": 80.0,
        "express_fee": 10.0,
        "total": 10.0,
    }


def test_bulk_threshold_boundary_quantities_nine_and_ten() -> None:
    nine_units = [{"price": 10.0, "quantity": 4}, {"price": 10.0, "quantity": 5}]
    ten_units = [{"price": 10.0, "quantity": 4}, {"price": 10.0, "quantity": 6}]

    below = calculate_bulk_order(nine_units, discount_percent=10.0)
    at_threshold = calculate_bulk_order(ten_units, discount_percent=10.0)

    assert below == {
        "subtotal": 90.0,
        "discount_percent": 10.0,
        "discount_amount": 9.0,
        "total": 81.0,
    }
    assert at_threshold == {
        "subtotal": 100.0,
        "discount_percent": 15.0,
        "discount_amount": 15.0,
        "total": 85.0,
    }


def test_zero_price_items_and_zero_express_fee() -> None:
    items = [{"price": 0, "quantity": 3}]

    assert calculate_express_order(items, discount_percent=25.0, express_fee=0.0) == {
        "subtotal": 0.0,
        "discount_amount": 0.0,
        "express_fee": 0.0,
        "total": 0.0,
    }


def test_boolean_and_non_finite_values_rejected() -> None:
    valid = [{"price": 10.0, "quantity": 1}]

    for bad_num in (True, False, float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            calculate_standard_order(valid, discount_percent=bad_num)
        with pytest.raises(ValueError):
            calculate_express_order(valid, express_fee=bad_num)
        with pytest.raises(ValueError):
            calculate_bulk_order([{"price": bad_num, "quantity": 1}])

    with pytest.raises(ValueError):
        calculate_standard_order([{"price": 10.0, "quantity": True}])


def test_negative_bounds_rejected_across_all_order_functions() -> None:
    with pytest.raises(ValueError):
        calculate_standard_order([{"price": -0.01, "quantity": 1}])

    with pytest.raises(ValueError):
        calculate_express_order([{"price": 10.0, "quantity": 0}])

    with pytest.raises(ValueError):
        calculate_bulk_order([{"price": 10.0, "quantity": 1}], discount_percent=-1.0)


def test_malformed_items_and_missing_fields_rejected() -> None:
    bad_container: Any = "not-a-list"
    with pytest.raises(ValueError):
        calculate_standard_order(bad_container)

    bad_item: Any = ["not-a-dict"]
    with pytest.raises(ValueError):
        calculate_express_order(bad_item)

    with pytest.raises(ValueError):
        calculate_bulk_order([{"price": 10.0}])

    bad_qty: Any = [{"price": 10.0, "quantity": 1.5}]
    with pytest.raises(ValueError):
        calculate_standard_order(bad_qty)


def test_nested_input_metadata_remains_unmutated() -> None:
    items = [
        {"price": 15.0, "quantity": 5, "meta": {"warehouse": "east", "flags": [1, 2]}},
        {"price": 20.0, "quantity": 5, "meta": {"warehouse": "west", "flags": [3]}},
    ]
    baseline = copy.deepcopy(items)

    calculate_standard_order(items, discount_percent=10.0)
    calculate_express_order(items, discount_percent=10.0, express_fee=9.0)
    calculate_bulk_order(items, discount_percent=10.0)

    assert items == baseline
