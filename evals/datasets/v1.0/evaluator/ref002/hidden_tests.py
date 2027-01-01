from typing import Any

import pytest
from report_generator import generate_sales_report


def test_boundary_min_amount_and_zero_amount_records() -> None:
    records = [
        {"category": "promo", "amount": 0.0, "quantity": 1, "status": "completed"},
        {"category": "promo", "amount": 50.0, "quantity": 2, "status": "completed"},
        {"category": "promo", "amount": 49.99, "quantity": 1, "status": "completed"},
    ]

    zero_filtered = generate_sales_report(records, min_amount=0.0)
    exact_boundary = generate_sales_report(records, min_amount=50.0)

    assert zero_filtered["record_count"] == 3
    assert zero_filtered["min_sale"] == 0.0
    assert zero_filtered["max_sale"] == 50.0

    assert exact_boundary["record_count"] == 1
    assert exact_boundary["total_revenue"] == 50.0
    assert exact_boundary["min_sale"] == 50.0


def test_category_whitespace_normalization_and_alphabetical_ordering() -> None:
    records = [
        {"category": " zoo ", "amount": 10.0, "quantity": 1, "status": "completed"},
        {"category": "audio", "amount": 20.0, "quantity": 1, "status": "completed"},
        {"category": "zoo", "amount": 15.0, "quantity": 2, "status": "completed"},
    ]

    report = generate_sales_report(records)

    assert [item["category"] for item in report["categories"]] == ["audio", "zoo"]
    assert report["categories"][1] == {
        "category": "zoo",
        "record_count": 2,
        "revenue": 25.0,
        "units": 3,
        "average_sale": 12.5,
    }


def test_top_category_tie_breaking_uses_alphabetical_order() -> None:
    records = [
        {"category": "zebra", "amount": 100.0, "quantity": 1, "status": "completed"},
        {"category": "alpha", "amount": 40.0, "quantity": 1, "status": "completed"},
        {"category": "alpha", "amount": 60.0, "quantity": 1, "status": "completed"},
        {"category": "middle", "amount": 99.99, "quantity": 1, "status": "completed"},
    ]

    report = generate_sales_report(records)

    assert report["top_category"] == "alpha"


def test_rounding_and_summary_statistics_precision() -> None:
    records = [
        {"category": "misc", "amount": 10.335, "quantity": 1, "status": "completed"},
        {"category": "misc", "amount": 10.335, "quantity": 2, "status": "completed"},
        {"category": "misc", "amount": 10.34, "quantity": 1, "status": "completed"},
    ]

    report = generate_sales_report(records)

    assert report["total_revenue"] == 31.01
    assert report["average_sale"] == 10.34
    assert report["min_sale"] == 10.34
    assert report["max_sale"] == 10.34
    assert report["categories"][0]["revenue"] == 31.01
    assert report["categories"][0]["average_sale"] == 10.34


def test_refunded_records_excluded_by_default_and_included_when_requested() -> None:
    records = [
        {"category": "books", "amount": 40.0, "quantity": 2, "status": "completed"},
        {"category": "books", "amount": 60.0, "quantity": 3, "status": "refunded"},
    ]

    without_refunds = generate_sales_report(records)
    with_refunds = generate_sales_report(records, include_refunded=True)

    assert without_refunds["record_count"] == 1
    assert without_refunds["total_revenue"] == 40.0
    assert without_refunds["total_units"] == 2

    assert with_refunds["record_count"] == 2
    assert with_refunds["total_revenue"] == 100.0
    assert with_refunds["total_units"] == 5


def test_validation_rejects_invalid_record_even_when_filtered_out() -> None:
    records = [
        {"category": "books", "amount": 20.0, "quantity": 1, "status": "completed"},
        {"category": "games", "amount": float("nan"), "quantity": 1, "status": "refunded"},
    ]

    with pytest.raises(ValueError):
        generate_sales_report(records, category="books", include_refunded=False)

    bad_records: list[dict[str, Any]] = [
        {"category": "books", "amount": 10.0, "quantity": True, "status": "completed"}
    ]
    with pytest.raises(ValueError):
        generate_sales_report(bad_records)


def test_validation_rejects_invalid_container_and_filter_arguments() -> None:
    bad_container: Any = ("not", "a", "list")
    with pytest.raises(ValueError):
        generate_sales_report(bad_container)

    bad_include: Any = "yes"
    with pytest.raises(ValueError):
        generate_sales_report([], include_refunded=bad_include)

    with pytest.raises(ValueError):
        generate_sales_report([], min_amount=-0.01)

    with pytest.raises(ValueError):
        generate_sales_report([], min_amount=float("inf"))


def test_repeated_calls_produce_consistent_independent_outputs() -> None:
    records = [
        {"category": "tools", "amount": 55.0, "quantity": 2, "status": "completed"},
        {"category": "books", "amount": 25.0, "quantity": 1, "status": "completed"},
    ]

    first = generate_sales_report(records)
    first["categories"].append({"category": "injected"})
    first["record_count"] = 999

    second = generate_sales_report(records)

    assert second["record_count"] == 2
    assert [item["category"] for item in second["categories"]] == ["books", "tools"]
