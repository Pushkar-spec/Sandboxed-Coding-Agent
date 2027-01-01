from __future__ import annotations

import math
from typing import Any


def calculate_standard_order(
    items: list[dict[str, Any]],
    discount_percent: float = 0.0,
) -> dict[str, float]:
    """Calculate subtotal, discount amount, and final total for a standard order."""

    if not isinstance(items, list):
        raise ValueError("items must be a list of item dictionaries.")
    if isinstance(discount_percent, bool) or not isinstance(discount_percent, (int, float)):
        raise ValueError("discount_percent must be a finite number.")
    if not math.isfinite(float(discount_percent)) or not (0.0 <= float(discount_percent) <= 100.0):
        raise ValueError("discount_percent must be between 0 and 100.")

    raw_subtotal = 0.0
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each item must be a dictionary.")
        if "price" not in item or "quantity" not in item:
            raise ValueError("Each item must contain 'price' and 'quantity'.")
        price = item["price"]
        quantity = item["quantity"]
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("Item price must be a finite number.")
        if not math.isfinite(float(price)) or float(price) < 0.0:
            raise ValueError("Item price must be non-negative.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Item quantity must be an integer >= 1.")
        raw_subtotal += float(price) * quantity

    subtotal = round(raw_subtotal, 2)
    discount_amount = round(subtotal * (float(discount_percent) / 100.0), 2)
    total = round(subtotal - discount_amount, 2)
    return {
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "total": total,
    }


def calculate_express_order(
    items: list[dict[str, Any]],
    discount_percent: float = 0.0,
    express_fee: float = 15.0,
) -> dict[str, float]:
    """Calculate subtotal, discount amount, express fee, and total for an express order."""

    if not isinstance(items, list):
        raise ValueError("items must be a list of item dictionaries.")
    if isinstance(discount_percent, bool) or not isinstance(discount_percent, (int, float)):
        raise ValueError("discount_percent must be a finite number.")
    if not math.isfinite(float(discount_percent)) or not (0.0 <= float(discount_percent) <= 100.0):
        raise ValueError("discount_percent must be between 0 and 100.")
    if isinstance(express_fee, bool) or not isinstance(express_fee, (int, float)):
        raise ValueError("express_fee must be a finite number.")
    if not math.isfinite(float(express_fee)) or float(express_fee) < 0.0:
        raise ValueError("express_fee must be non-negative.")

    raw_subtotal = 0.0
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each item must be a dictionary.")
        if "price" not in item or "quantity" not in item:
            raise ValueError("Each item must contain 'price' and 'quantity'.")
        price = item["price"]
        quantity = item["quantity"]
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("Item price must be a finite number.")
        if not math.isfinite(float(price)) or float(price) < 0.0:
            raise ValueError("Item price must be non-negative.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Item quantity must be an integer >= 1.")
        raw_subtotal += float(price) * quantity

    subtotal = round(raw_subtotal, 2)
    discount_amount = round(subtotal * (float(discount_percent) / 100.0), 2)
    applied_fee = 0.0 if not items else round(float(express_fee), 2)
    total = round(subtotal - discount_amount + applied_fee, 2)
    return {
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "express_fee": applied_fee,
        "total": total,
    }


def calculate_bulk_order(
    items: list[dict[str, Any]],
    discount_percent: float = 0.0,
) -> dict[str, float]:
    """Calculate totals for a bulk order with a 5% bonus discount at 10+ total units."""

    if not isinstance(items, list):
        raise ValueError("items must be a list of item dictionaries.")
    if isinstance(discount_percent, bool) or not isinstance(discount_percent, (int, float)):
        raise ValueError("discount_percent must be a finite number.")
    if not math.isfinite(float(discount_percent)) or not (0.0 <= float(discount_percent) <= 100.0):
        raise ValueError("discount_percent must be between 0 and 100.")

    raw_subtotal = 0.0
    total_units = 0
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each item must be a dictionary.")
        if "price" not in item or "quantity" not in item:
            raise ValueError("Each item must contain 'price' and 'quantity'.")
        price = item["price"]
        quantity = item["quantity"]
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("Item price must be a finite number.")
        if not math.isfinite(float(price)) or float(price) < 0.0:
            raise ValueError("Item price must be non-negative.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Item quantity must be an integer >= 1.")
        raw_subtotal += float(price) * quantity
        total_units += quantity

    effective_discount = (
        min(float(discount_percent) + 5.0, 100.0) if total_units >= 10 else float(discount_percent)
    )
    subtotal = round(raw_subtotal, 2)
    discount_amount = round(subtotal * (effective_discount / 100.0), 2)
    total = round(subtotal - discount_amount, 2)
    return {
        "subtotal": subtotal,
        "discount_percent": round(effective_discount, 2),
        "discount_amount": discount_amount,
        "total": total,
    }
