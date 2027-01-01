from calculator import add, multiply


def test_add_positive_integers() -> None:
    assert add(2, 3) == 5


def test_multiply_positive_integers() -> None:
    assert multiply(3, 4) == 12
