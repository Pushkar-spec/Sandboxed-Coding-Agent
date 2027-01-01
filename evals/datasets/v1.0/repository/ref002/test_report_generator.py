import copy

import pytest
from report_generator import generate_sales_report


def test_basic_sales_report_aggregation_and_ordering() -> None:
    records = [
        {"category": "electronics", "amount": 120.0, "quantity": 1, "status": "completed"},
        {"category": "books", "amount": 30.0, "quantity": 2, "status": "completed"},
        {"category": "electronics", "amount": 80.0, "quantity": 3, "status": "completed"},
    ]

    report = generate_sales_report(records)

    assert report == {
        "record_count": 3,
        "total_revenue": 230.0,
        "total_units": 6,
        "average_sale": 76.67,
        "min_sale": 30.0,
        "max_sale": 120.0,
        "categories": [
            {
                "category": "books",
                "record_count": 1,
                "revenue": 30.0,
                "units": 2,
                "average_sale": 30.0,
            },
            {
                "category": "electronics",
                "record_count": 2,
                "revenue": 200.0,
                "units": 4,
                "average_sale": 100.0,
            },
        ],
        "top_category": "electronics",
    }


def test_empty_records_and_no_matching_filters() -> None:
    expected_empty = {
        "record_count": 0,
        "total_revenue": 0.0,
        "total_units": 0,
        "average_sale": 0.0,
        "min_sale": 0.0,
        "max_sale": 0.0,
        "categories": [],
        "top_category": None,
    }

    assert generate_sales_report([]) == expected_empty
    assert (
        generate_sales_report(
            [{"category": "books", "amount": 10.0, "quantity": 1, "status": "refunded"}]
        )
        == expected_empty
    )


def test_filtering_by_category_min_amount_and_refunded() -> None:
    records = [
        {"category": "books", "amount": 15.0, "quantity": 1, "status": "completed"},
        {"category": "books", "amount": 45.0, "quantity": 2, "status": "refunded"},
        {"category": "games", "amount": 60.0, "quantity": 1, "status": "completed"},
    ]

    filtered = generate_sales_report(
        records,
        category="books",
        min_amount=20.0,
        include_refunded=True,
    )

    assert filtered["record_count"] == 1
    assert filtered["total_revenue"] == 45.0
    assert filtered["total_units"] == 2
    assert filtered["top_category"] == "books"


def test_duplicate_records_are_all_aggregated() -> None:
    sale = {"category": "books", "amount": 25.0, "quantity": 2, "status": "completed"}
    records = [dict(sale), dict(sale)]

    report = generate_sales_report(records)

    assert report["record_count"] == 2
    assert report["total_revenue"] == 50.0
    assert report["total_units"] == 4


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_sales_report(
            [{"category": "books", "amount": -5.0, "quantity": 1, "status": "completed"}]
        )

    with pytest.raises(ValueError):
        generate_sales_report([], category="   ")

    with pytest.raises(ValueError):
        generate_sales_report(
            [{"category": "books", "amount": 10.0, "quantity": 1, "status": "pending"}]
        )


def test_input_records_are_not_mutated() -> None:
    records = [
        {
            "category": " books ",
            "amount": 20.0,
            "quantity": 1,
            "status": "completed",
            "meta": {"region": "us"},
        }
    ]
    baseline = copy.deepcopy(records)

    generate_sales_report(records, category="books")

    assert records == baseline
