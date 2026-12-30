def calculate_discounted_price(
    price: float,
    discount_percent: float
) -> float:
    discount_amount = price * discount_percent / 100
    return discount_amount
