from __future__ import annotations

import math


def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number, not {type(value).__name__}.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be a finite number.")
    return numeric


def add(a: float, b: float) -> float:
    """Return the sum of two finite real numbers as a float."""

    return _validate_operand(a, "a") + _validate_operand(b, "b")


def subtract(a: float, b: float) -> float:
    """Return the difference (a - b) of two finite real numbers as a float."""

    return _validate_operand(a, "a") - _validate_operand(b, "b")


def multiply(a: float, b: float) -> float:
    """Return the product of two finite real numbers as a float."""

    return _validate_operand(a, "a") * _validate_operand(b, "b")


def divide(a: float, b: float) -> float:
    """Return the quotient (a / b) of two finite real numbers, rejecting division by zero."""

    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return left / right
