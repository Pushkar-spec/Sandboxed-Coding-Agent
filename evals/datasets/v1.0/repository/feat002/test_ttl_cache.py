import pytest
from ttl_cache import TTLCache


class FakeClock:
    def __init__(self, initial: float = 0.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_set_and_get_without_ttl() -> None:
    clock = FakeClock(100.0)
    cache = TTLCache(clock=clock)

    cache.set("user", "alice")
    assert cache.get("user") == "alice"

    clock.advance(10_000.0)
    assert cache.get("user") == "alice"


def test_default_ttl_expiration() -> None:
    clock = FakeClock(10.0)
    cache = TTLCache(default_ttl=5.0, clock=clock)

    cache.set("token", "abc")
    clock.advance(4.0)
    assert cache.get("token") == "abc"

    clock.advance(1.0)
    assert cache.get("token") is None


def test_per_entry_ttl_overrides_default() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(default_ttl=10.0, clock=clock)

    cache.set("short", "val", ttl=2.0)
    clock.advance(1.5)
    assert cache.get("short") == "val"

    clock.advance(0.5)
    assert cache.get("short") is None


def test_overwrite_updates_value_and_expiration() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(default_ttl=5.0, clock=clock)

    cache.set("k", "v1")
    clock.advance(3.0)
    cache.set("k", "v2", ttl=5.0)

    clock.advance(3.0)
    assert cache.get("k") == "v2"

    clock.advance(2.0)
    assert cache.get("k") is None


def test_delete_and_clear() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(clock=clock)
    cache.set("a", 1)
    cache.set("b", 2)

    cache.delete("a")
    assert cache.get("a") is None
    assert cache.get("b") == 2

    cache.delete("missing")
    cache.clear()
    assert cache.get("b") is None


def test_non_positive_ttl_raises_value_error() -> None:
    clock = FakeClock(0.0)
    with pytest.raises(ValueError):
        TTLCache(default_ttl=0, clock=clock)

    with pytest.raises(ValueError):
        TTLCache(default_ttl=-1, clock=clock)

    cache = TTLCache(clock=clock)
    with pytest.raises(ValueError):
        cache.set("k", "v", ttl=0)

    with pytest.raises(ValueError):
        cache.set("k", "v", ttl=-2.5)


def test_nan_and_infinite_ttl_raise_value_error() -> None:
    clock = FakeClock(0.0)
    for bad_ttl in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            TTLCache(default_ttl=bad_ttl, clock=clock)

    cache = TTLCache(clock=clock)
    for bad_ttl in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            cache.set("k", "v", ttl=bad_ttl)


def test_unhashable_keys_raise_type_error() -> None:
    cache = TTLCache(clock=FakeClock(0.0))
    unhashable_key: list[str] = ["a", "b"]

    with pytest.raises(TypeError):
        cache.set(unhashable_key, "value")  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        cache.get(unhashable_key)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        cache.delete(unhashable_key)  # type: ignore[arg-type]


def test_storing_none_value() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(default_ttl=5.0, clock=clock)

    cache.set("nullable", None)
    assert cache.get("nullable") is None
    assert cache.delete("nullable") is True
    assert cache.delete("nullable") is False
