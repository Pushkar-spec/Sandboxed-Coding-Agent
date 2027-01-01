from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeededMutation:
    """Seeded buggy variant of calculator.py for mutation testing."""

    mutation_id: str
    description: str
    source: str


MUTATIONS: tuple[SeededMutation, ...] = (
    SeededMutation(
        mutation_id="subtract_reverses_operands",
        description="subtract(a, b) erroneously returns b - a instead of a - b.",
        source="""from __future__ import annotations
import math

def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be finite.")
    return numeric

def add(a: float, b: float) -> float:
    return _validate_operand(a, "a") + _validate_operand(b, "b")

def subtract(a: float, b: float) -> float:
    return _validate_operand(b, "b") - _validate_operand(a, "a")

def multiply(a: float, b: float) -> float:
    return _validate_operand(a, "a") * _validate_operand(b, "b")

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return left / right
""",
    ),
    SeededMutation(
        mutation_id="divide_truncates_fraction",
        description="divide(a, b) performs floor division instead of true float division.",
        source="""from __future__ import annotations
import math

def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be finite.")
    return numeric

def add(a: float, b: float) -> float:
    return _validate_operand(a, "a") + _validate_operand(b, "b")

def subtract(a: float, b: float) -> float:
    return _validate_operand(a, "a") - _validate_operand(b, "b")

def multiply(a: float, b: float) -> float:
    return _validate_operand(a, "a") * _validate_operand(b, "b")

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return float(left // right)
""",
    ),
    SeededMutation(
        mutation_id="divide_zero_returns_zero",
        description="divide(a, 0) returns 0.0 instead of raising ZeroDivisionError.",
        source="""from __future__ import annotations
import math

def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be finite.")
    return numeric

def add(a: float, b: float) -> float:
    return _validate_operand(a, "a") + _validate_operand(b, "b")

def subtract(a: float, b: float) -> float:
    return _validate_operand(a, "a") - _validate_operand(b, "b")

def multiply(a: float, b: float) -> float:
    return _validate_operand(a, "a") * _validate_operand(b, "b")

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        return 0.0
    return left / right
""",
    ),
    SeededMutation(
        mutation_id="multiply_zero_bypass",
        description="multiply(a, 0) erroneously returns a when b is 0.",
        source="""from __future__ import annotations
import math

def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be finite.")
    return numeric

def add(a: float, b: float) -> float:
    return _validate_operand(a, "a") + _validate_operand(b, "b")

def subtract(a: float, b: float) -> float:
    return _validate_operand(a, "a") - _validate_operand(b, "b")

def multiply(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        return left
    return left * right

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return left / right
""",
    ),
    SeededMutation(
        mutation_id="add_mishandles_negative_numbers",
        description="add(a, b) drops signs when both operands are negative.",
        source="""from __future__ import annotations
import math

def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be finite.")
    return numeric

def add(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if left < 0.0 and right < 0.0:
        return abs(left) + abs(right)
    return left + right

def subtract(a: float, b: float) -> float:
    return _validate_operand(a, "a") - _validate_operand(b, "b")

def multiply(a: float, b: float) -> float:
    return _validate_operand(a, "a") * _validate_operand(b, "b")

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return left / right
""",
    ),
    SeededMutation(
        mutation_id="accepts_boolean_operands",
        description="Calculator fails to reject bool operands with TypeError.",
        source="""from __future__ import annotations
import math

def _validate_operand(value: object, name: str) -> float:
    if not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"Operand '{name}' must be finite.")
    return numeric

def add(a: float, b: float) -> float:
    return _validate_operand(a, "a") + _validate_operand(b, "b")

def subtract(a: float, b: float) -> float:
    return _validate_operand(a, "a") - _validate_operand(b, "b")

def multiply(a: float, b: float) -> float:
    return _validate_operand(a, "a") * _validate_operand(b, "b")

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return left / right
""",
    ),
    SeededMutation(
        mutation_id="accepts_non_finite_floats",
        description="Calculator fails to reject NaN/inf operands with ValueError.",
        source="""from __future__ import annotations

def _validate_operand(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Operand '{name}' must be a real number.")
    return float(value)

def add(a: float, b: float) -> float:
    return _validate_operand(a, "a") + _validate_operand(b, "b")

def subtract(a: float, b: float) -> float:
    return _validate_operand(a, "a") - _validate_operand(b, "b")

def multiply(a: float, b: float) -> float:
    return _validate_operand(a, "a") * _validate_operand(b, "b")

def divide(a: float, b: float) -> float:
    left = _validate_operand(a, "a")
    right = _validate_operand(b, "b")
    if right == 0.0:
        raise ZeroDivisionError("Cannot divide by zero.")
    return left / right
""",
    ),
)
