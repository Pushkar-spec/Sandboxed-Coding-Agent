import pytest
from calculator import calculate_discounted_price


def test_calculates_twenty_percent_discount() -> None:
    assert calculate_discounted_price(1000, 20) == pytest.approx(800)


def test_calculates_ten_percent_discount() -> None:
    assert calculate_discounted_price(500, 10) == pytest.approx(450)


def test_zero_discount_returns_original_price() -> None:
    assert calculate_discounted_price(200, 0) == pytest.approx(200)
