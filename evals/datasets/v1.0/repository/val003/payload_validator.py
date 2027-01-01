from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ValidationErrorItem:
    """Single structured validation error for a payload field."""

    field: str
    message: str


class PayloadValidationError(ValueError):
    """Raised when an API payload fails schema or semantic validation."""

    def __init__(self, errors: Sequence[ValidationErrorItem]) -> None:
        self.errors: tuple[ValidationErrorItem, ...] = tuple(errors)
        summary = "; ".join(f"{item.field}: {item.message}" for item in self.errors)
        super().__init__(summary or "Payload validation failed.")


def validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate an incoming API payload and return a clean deep copy when valid."""

    raise NotImplementedError("validate_payload is not implemented yet.")
