from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeededMutation:
    """Seeded buggy variant of order_service.py for mutation testing."""

    mutation_id: str
    description: str
    source: str


_PREAMBLE = """from __future__ import annotations

import copy
import math
from typing import Any, Protocol


class OrderServiceError(Exception):
    pass


class OrderValidationError(ValueError, OrderServiceError):
    pass


class InsufficientInventoryError(OrderServiceError):
    pass


class PaymentFailedError(OrderServiceError):
    pass


class OrderPersistenceError(OrderServiceError):
    pass


class InventoryService(Protocol):
    def has_stock(self, product_id: str, quantity: int) -> bool: ...


class PaymentGateway(Protocol):
    def charge(self, customer_id: str, amount: float) -> str: ...


class OrderRepository(Protocol):
    def save(self, order: dict[str, Any]) -> None: ...


def _require_non_empty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OrderValidationError(f"'{name}' must be a non-empty string.")
    return value


class OrderService:
    def __init__(
        self,
        inventory: InventoryService,
        payment: PaymentGateway,
        repository: OrderRepository,
    ) -> None:
        self._inventory = inventory
        self._payment = payment
        self._repository = repository
"""


MUTATIONS: tuple[SeededMutation, ...] = (
    SeededMutation(
        mutation_id="charges_payment_before_inventory_check",
        description="Charges payment before validating inventory.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(str(exc)) from exc
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Invalid transaction ID.")
        if not self._inventory.has_stock(clean_product_id, quantity):
            raise InsufficientInventoryError("Insufficient stock.")
        order_record = {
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
            raise OrderPersistenceError(str(exc)) from exc
        return order_record
""",
    ),
    SeededMutation(
        mutation_id="ignores_insufficient_inventory_and_charges",
        description="Proceeds to charge payment and save even when has_stock returns False.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        self._inventory.has_stock(clean_product_id, quantity)
        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(str(exc)) from exc
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Invalid transaction ID.")
        order_record = {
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
            raise OrderPersistenceError(str(exc)) from exc
        return order_record
""",
    ),
    SeededMutation(
        mutation_id="saves_order_despite_payment_failure",
        description="Saves completed order record even when payment gateway raises.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        if not self._inventory.has_stock(clean_product_id, quantity):
            raise InsufficientInventoryError("Insufficient stock.")
        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception:
            transaction_id = "failed-fallback"
        order_record = {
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
            raise OrderPersistenceError(str(exc)) from exc
        return order_record
""",
    ),
    SeededMutation(
        mutation_id="swallows_repository_failure",
        description="Returns completed status even when repository.save raises.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        if not self._inventory.has_stock(clean_product_id, quantity):
            raise InsufficientInventoryError("Insufficient stock.")
        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(str(exc)) from exc
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Invalid transaction ID.")
        order_record = {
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
        except Exception:
            pass
        return order_record
""",
    ),
    SeededMutation(
        mutation_id="passes_wrong_customer_id_to_payment",
        description="Passes order_id instead of customer_id to payment.charge.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        if not self._inventory.has_stock(clean_product_id, quantity):
            raise InsufficientInventoryError("Insufficient stock.")
        try:
            transaction_id = self._payment.charge(clean_order_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(str(exc)) from exc
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Invalid transaction ID.")
        order_record = {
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
            raise OrderPersistenceError(str(exc)) from exc
        return order_record
""",
    ),
    SeededMutation(
        mutation_id="skips_repository_save_call",
        description="Returns completed order without invoking repository.save.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        if not self._inventory.has_stock(clean_product_id, quantity):
            raise InsufficientInventoryError("Insufficient stock.")
        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(str(exc)) from exc
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Invalid transaction ID.")
        return {
            "order_id": clean_order_id,
            "customer_id": clean_customer_id,
            "product_id": clean_product_id,
            "quantity": quantity,
            "amount": normalized_amount,
            "transaction_id": transaction_id,
            "status": "completed",
        }
""",
    ),
    SeededMutation(
        mutation_id="passes_hardcoded_quantity_to_inventory",
        description="Always passes quantity=1 to inventory.has_stock.",
        source=_PREAMBLE
        + """
    def place_order(
        self, order_id: str, customer_id: str, product_id: str, quantity: int, amount: float
    ) -> dict[str, Any]:
        clean_order_id = _require_non_empty_str(order_id, "order_id")
        clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
        clean_product_id = _require_non_empty_str(product_id, "product_id")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise OrderValidationError("'quantity' must be an integer > 0.")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, (int, float))
            or not math.isfinite(float(amount))
            or float(amount) <= 0.0
        ):
            raise OrderValidationError("'amount' must be finite positive.")
        normalized_amount = float(amount)
        if not self._inventory.has_stock(clean_product_id, 1):
            raise InsufficientInventoryError("Insufficient stock.")
        try:
            transaction_id = self._payment.charge(clean_customer_id, normalized_amount)
        except Exception as exc:
            raise PaymentFailedError(str(exc)) from exc
        if not isinstance(transaction_id, str) or not transaction_id.strip():
            raise PaymentFailedError("Invalid transaction ID.")
        order_record = {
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
            raise OrderPersistenceError(str(exc)) from exc
        return order_record
""",
    ),
)
