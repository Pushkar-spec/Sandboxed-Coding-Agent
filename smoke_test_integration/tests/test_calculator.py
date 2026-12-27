from calculator import add


def test_add_positive_numbers():
    assert add(2, 3) == 5


def test_add_negative_numbers():
    assert add(-2, -3) == -5


def test_add_positive_and_negative():
    assert add(10, -3) == 7


def test_add_zero():
    assert add(5, 0) == 5


def test_add_two_zeros():
    assert add(0, 0) == 0


def test_add_large_numbers():
    assert add(100000, 200000) == 300000


def test_add_same_numbers():
    assert add(7, 7) == 14