# TEST002: Write unit tests for an order service with mock dependencies

## Task ID

test002

## Category

Test engineering

## Difficulty

Medium

## Language

Python

## Problem description

`order_service.py` implements `OrderService`, which coordinates inventory validation, payment charging, and order persistence across three injected dependencies (`InventoryService`, `PaymentGateway`, `OrderRepository`). The existing `test_order_service.py` file contains only a basic placeholder test.

Your task is to write a thorough, deterministic unit test suite in `test_order_service.py` using mocks or fakes without modifying `order_service.py` or using external services.

## Requirements

1. Edit **only** `test_order_service.py`. Do **not** modify `order_service.py`.
2. Use deterministic mocks or fakes implementing `InventoryService`, `PaymentGateway`, and `OrderRepository`. Do not call real network/database services.
3. Cover all specified behaviour in `test_order_service.py`:
   - successful order creation returning the `"completed"` order record,
   - insufficient inventory raising `InsufficientInventoryError`,
   - no payment attempt and no repository save when inventory validation fails,
   - payment failure (exception or invalid/blank transaction ID) raising `PaymentFailedError` without saving a completed order,
   - repository failure raising `OrderPersistenceError` so failed persistence is never reported as completed,
   - exact dependency calls and forwarded arguments (`has_stock(product_id, quantity)`, `charge(customer_id, amount)`, `save(order)`),
   - exact dependency-call ordering: inventory check -> payment charge -> repository save,
   - input validation raising `OrderValidationError` for invalid arguments without calling dependencies.

## Public interface (`order_service.py`)

```python
class OrderServiceError(Exception): ...
class OrderValidationError(ValueError, OrderServiceError): ...
class InsufficientInventoryError(OrderServiceError): ...
class PaymentFailedError(OrderServiceError): ...
class OrderPersistenceError(OrderServiceError): ...


class InventoryService(Protocol):
    def has_stock(self, product_id: str, quantity: int) -> bool: ...


class PaymentGateway(Protocol):
    def charge(self, customer_id: str, amount: float) -> str: ...


class OrderRepository(Protocol):
    def save(self, order: dict[str, Any]) -> None: ...


class OrderService:
    def __init__(
        self,
        inventory: InventoryService,
        payment: PaymentGateway,
        repository: OrderRepository,
    ) -> None: ...

    def place_order(
        self,
        order_id: str,
        customer_id: str,
        product_id: str,
        quantity: int,
        amount: float,
    ) -> dict[str, Any]: ...
```

## Constraints

- Edit only `test_order_service.py`. Do not modify production code.
- Use only Python standard library utilities (`unittest.mock` or plain fakes) and `pytest`.
- Keep all tests deterministic and isolated.

## Acceptance criteria

- `order_service.py` remains byte-for-byte unmodified.
- All tests in `test_order_service.py` pass against `order_service.py`.
- Submitted tests detect all seeded service and interaction defects during evaluation.
