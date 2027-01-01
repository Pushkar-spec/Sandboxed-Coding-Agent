from typing import Any

from order_service import OrderService


class _StubInventory:
    def has_stock(self, product_id: str, quantity: int) -> bool:
        return True


class _StubPayment:
    def charge(self, customer_id: str, amount: float) -> str:
        return "tx-001"


class _StubRepository:
    def save(self, order: dict[str, Any]) -> None:
        return None


def test_place_order_basic_success() -> None:
    service = OrderService(_StubInventory(), _StubPayment(), _StubRepository())

    result = service.place_order("ord-1", "cust-1", "prod-1", 2, 50.0)

    assert result["status"] == "completed"
    assert result["transaction_id"] == "tx-001"
