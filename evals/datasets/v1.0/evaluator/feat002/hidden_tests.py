import pytest
from ttl_cache import TTLCache


class FakeClock:
    def __init__(self, initial: float = 0.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_exact_expiration_boundary_with_fake_clock() -> None:
    clock = FakeClock(100.0)
    cache = TTLCache(default_ttl=10.0, clock=clock)

    cache.set("item", "alive")
    clock.now = 109.999
    assert cache.get("item") == "alive"

    clock.now = 110.0
    assert cache.get("item") is None


def test_overwrite_shortens_extends_and_revives_entry() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(clock=clock)

    cache.set("x", "first", ttl=10.0)
    clock.advance(2.0)
    cache.set("x", "shortened", ttl=3.0)
    clock.advance(2.0)
    assert cache.get("x") == "shortened"
    clock.advance(1.0)
    assert cache.get("x") is None

    cache.set("x", "revived", ttl=4.0)
    clock.advance(3.0)
    assert cache.get("x") == "revived"
    cache.set("x", "permanent", ttl=None)
    clock.advance(500.0)
    assert cache.get("x") == "permanent"


def test_delete_missing_live_and_expired_keys() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(default_ttl=5.0, clock=clock)

    assert cache.get("missing") is None
    cache.delete("missing")

    cache.set("live", 42)
    cache.delete("live")
    assert cache.get("live") is None

    cache.set("expiring", 99)
    clock.advance(6.0)
    cache.delete("expiring")
    assert cache.get("expiring") is None


def test_zero_negative_and_invalid_ttl_values() -> None:
    clock = FakeClock(0.0)
    invalid_ttls: tuple[object, ...] = (
        0,
        0.0,
        -0.1,
        -10,
        True,
        False,
        "5",
        float("nan"),
        float("inf"),
        float("-inf"),
    )

    for bad in invalid_ttls:
        with pytest.raises(ValueError):
            TTLCache(default_ttl=bad, clock=clock)  # type: ignore[arg-type]

    cache = TTLCache(default_ttl=5.0, clock=clock)
    for bad in invalid_ttls:
        with pytest.raises(ValueError):
            cache.set("k", "v", ttl=bad)  # type: ignore[arg-type]


def test_default_ttl_and_per_entry_override_together() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(default_ttl=5.0, clock=clock)

    cache.set("uses_default", "d")
    cache.set("custom_long", "l", ttl=12.0)
    cache.set("custom_short", "s", ttl=2.0)

    clock.advance(3.0)
    assert cache.get("custom_short") is None
    assert cache.get("uses_default") == "d"
    assert cache.get("custom_long") == "l"

    clock.advance(3.0)
    assert cache.get("uses_default") is None
    assert cache.get("custom_long") == "l"

    clock.advance(6.0)
    assert cache.get("custom_long") is None


def test_independent_cache_instances() -> None:
    clock_a = FakeClock(0.0)
    clock_b = FakeClock(1000.0)
    cache_a = TTLCache(default_ttl=5.0, clock=clock_a)
    cache_b = TTLCache(default_ttl=10.0, clock=clock_b)

    cache_a.set("shared_key", "from_a")
    cache_b.set("shared_key", "from_b")

    clock_a.advance(6.0)
    assert cache_a.get("shared_key") is None
    assert cache_b.get("shared_key") == "from_b"

    cache_a.clear()
    assert cache_b.get("shared_key") == "from_b"


def test_unhashable_keys_raise_type_error_on_operations() -> None:
    cache = TTLCache(default_ttl=5.0, clock=FakeClock(0.0))
    bad_key: list[int] = [1, 2, 3]

    with pytest.raises(TypeError):
        cache.set(bad_key, "value")  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        cache.get(bad_key)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        cache.delete(bad_key)  # type: ignore[arg-type]


def test_stored_none_value_returns_none_and_tracks_expiration() -> None:
    clock = FakeClock(0.0)
    cache = TTLCache(default_ttl=5.0, clock=clock)

    cache.set("empty", None)
    assert cache.get("empty") is None
    assert cache.get("missing") is None

    # Live None entry can be deleted; after expiry, delete returns False.
    clock.advance(4.0)
    assert cache.delete("empty") is True
    assert cache.delete("empty") is False

    cache.set("empty_expiring", None, ttl=3.0)
    clock.advance(3.0)
    assert cache.get("empty_expiring") is None
    assert cache.delete("empty_expiring") is False
