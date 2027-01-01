from __future__ import annotations

import copy
import math
from typing import Any, Protocol


class OrderServiceError(Exception):
    """Base exception raised for OrderService domain failures."""


class OrderValidationError(ValueError, OrderServiceError):
    """Raised when place_order receives invalid input arguments."""


class InsufficientInventoryError(OrderServiceError):
    """Raised when requested inventory is unavailable."""


class PaymentFailedError(OrderServiceError):
    """Raised when payment charging fails or returns an invalid transaction ID."""


class OrderPersistenceError(OrderServiceError):
    """Raised when saving a paid order to the repository fails."""


class InventoryService(Protocol):
    """Dependency interface for checking stock availability."""

    def has_stock(self, product_id: str, quantity: int) -> bool: ...


class PaymentGateway(Protocol):
    """Dependency interface for charging customer payments."""

    def charge(self, customer_id: str, amount: float) -> str: ...


class OrderRepository(Protocol):
    """Dependency interface for persisting orders."""

    def save(self, order: dict[str, Any]) -> None: ...


def _require_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OrderValidationError(f"'{name}' must be a non-empty string.")
    return value


class OrderService:
    """Coordinates inventory checks, payment charging, and order persistence."""

    def __init__(
        self,
        inventory: InventoryService,
        payment: PaymentGateway,
        repository: OrderRepository,
    ) -> None:
        self._inventory = inventory
        self._payment = payment
        self._repository = repository

    def place_order(
        self,
        order_id: str,
        customer_id: str,
        product_id: str,
        quantity: int,
        amount: float,
    ) -> dict[str, Any]:
        """Validate inputs, check inventory, charge payment, and persist completed order."""

        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer greater than zero.")

        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be a finite positive number.")

        normalized_amount = float(amount)

        if not self._inventory.has_stock(clean_product_id, quantity):
            raise InsufficientInventoryError(
                f"Insufficient stock for product '{clean_product_id}' (requested {quantity})."
            )

        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(f"Payment charge failed: {exc}") from exc

        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Payment gateway returned an invalid transaction ID.")

        order_record: dict[str, Any] = {
            "order_id": clean_order_id,
            "customer_id": clean_customer_id,
            "product_id": clean_product_id,
            "quantity": quantity,
            "amount": normalized_amount,
            "transaction_id": transaction_id,
            "status": "completed",
        }

        try:
            self._repository.save(copy.deepcopy(order_record))
        except Exception as exc:
            raise OrderPersistenceError(f"Failed to save order '{clean_order_id}': {exc}") from exc

        return order_record
