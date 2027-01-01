from __future__ import annotations

import math
from typing import Any


def generate_sales_report(
    records: list[dict[str, Any]],
    category: str | None = None,
    min_amount: float | None = None,
    include_refunded: bool = False,
) -> dict[str, Any]:
    """Validate, filter, aggregate, and format a sales report summary."""

    if not isinstance(records, list):
        raise ValueError("records must be a list of dictionaries.")
    if not isinstance(include_refunded, bool):
        raise ValueError("include_refunded must be a boolean.")

    normalized_category_filter: str | None = None
    if category is not None:
        if not isinstance(category, str) or not category.strip():
            raise ValueError("category filter must be a non-empty string when provided.")
        normalized_category_filter = category.strip()

    normalized_min_amount: float | None = None
    if min_amount is not None:
        if isinstance(min_amount, bool) or not isinstance(min_amount, (int, float)):
            raise ValueError("min_amount must be a finite non-negative number.")
        if not math.isfinite(float(min_amount)) or float(min_amount) < 0.0:
            raise ValueError("min_amount must be a finite non-negative number.")
        normalized_min_amount = float(min_amount)

    category_totals: dict[str, dict[str, Any]] = {}
    filtered_count = 0
    total_revenue_raw = 0.0
    total_units = 0
    min_sale_raw: float | None = None
    max_sale_raw: float | None = None

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each sales record must be a dictionary.")
        for required_key in ("category", "amount", "quantity", "status"):
            if required_key not in record:
                raise ValueError(f"Missing required field '{required_key}' in sales record.")

        raw_cat = record["category"]
        if not isinstance(raw_cat, str) or not raw_cat.strip():
            raise ValueError("Record 'category' must be a non-empty string.")
        record_cat = raw_cat.strip()

        raw_amount = record["amount"]
        if isinstance(raw_amount, bool) or not isinstance(raw_amount, (int, float)):
            raise ValueError("Record 'amount' must be a finite non-negative number.")
        if not math.isfinite(float(raw_amount)) or float(raw_amount) < 0.0:
            raise ValueError("Record 'amount' must be a finite non-negative number.")
        amount_value = float(raw_amount)

        raw_qty = record["quantity"]
        if isinstance(raw_qty, bool) or not isinstance(raw_qty, int) or raw_qty < 1:
            raise ValueError("Record 'quantity' must be an integer >= 1.")

        raw_status = record["status"]
        if not isinstance(raw_status, str) or raw_status not in ("completed", "refunded"):
            raise ValueError("Record 'status' must be 'completed' or 'refunded'.")

        if raw_status == "refunded" and not include_refunded:
            continue
        if normalized_category_filter is not None and record_cat != normalized_category_filter:
            continue
        if normalized_min_amount is not None and amount_value < normalized_min_amount:
            continue

        filtered_count += 1
        total_revenue_raw += amount_value
        total_units += raw_qty

        if min_sale_raw is None or amount_value < min_sale_raw:
            min_sale_raw = amount_value
        if max_sale_raw is None or amount_value > max_sale_raw:
            max_sale_raw = amount_value

        if record_cat not in category_totals:
            category_totals[record_cat] = {
                "record_count": 0,
                "revenue_raw": 0.0,
                "units": 0,
            }
        category_totals[record_cat]["record_count"] += 1
        category_totals[record_cat]["revenue_raw"] += amount_value
        category_totals[record_cat]["units"] += raw_qty

    if filtered_count == 0:
        return {
            "record_count": 0,
            "total_revenue": 0.0,
            "total_units": 0,
            "average_sale": 0.0,
            "min_sale": 0.0,
            "max_sale": 0.0,
            "categories": [],
            "top_category": None,
        }

    formatted_categories: list[dict[str, Any]] = []
    for cat_name in sorted(category_totals):
        bucket = category_totals[cat_name]
        cat_count = bucket["record_count"]
        cat_revenue = round(bucket["revenue_raw"], 2)
        formatted_categories.append(
            {
                "category": cat_name,
                "record_count": cat_count,
                "revenue": cat_revenue,
                "units": bucket["units"],
                "average_sale": round(bucket["revenue_raw"] / cat_count, 2),
            }
        )

    best_category = min(
        formatted_categories,
        key=lambda item: (-item["revenue"], item["category"]),
    )["category"]

    return {
        "record_count": filtered_count,
        "total_revenue": round(total_revenue_raw, 2),
        "total_units": total_units,
        "average_sale": round(total_revenue_raw / filtered_count, 2),
        "min_sale": round(min_sale_raw if min_sale_raw is not None else 0.0, 2),
        "max_sale": round(max_sale_raw if max_sale_raw is not None else 0.0, 2),
        "categories": formatted_categories,
        "top_category": best_category,
    }
