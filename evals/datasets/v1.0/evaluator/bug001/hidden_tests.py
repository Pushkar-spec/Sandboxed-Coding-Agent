import pytest
from calculator import calculate_discounted_price


def test_h1_twenty_five_percent_discount() -> None:
    assert calculate_discounted_price(1000, 25) == pytest.approx(750)


def test_h2_hundred_percent_discount() -> None:
    assert calculate_discounted_price(100, 100) == pytest.approx(0)


def test_h3_zero_price() -> None:
    assert calculate_discounted_price(0, 20) == pytest.approx(0)


def test_h4_decimal_price_ten_percent_discount() -> None:
    assert calculate_discounted_price(99.99, 10) == pytest.approx(89.991)


def test_h5_fractional_discount_percent() -> None:
    assert calculate_discounted_price(250, 12.5) == pytest.approx(218.75)


def test_h6_fifty_percent_on_unit_price() -> None:
    assert calculate_discounted_price(1, 50) == pytest.approx(0.5)
