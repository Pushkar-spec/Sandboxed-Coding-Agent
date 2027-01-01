# FEAT002: Implement in-memory cache with TTL

## Task ID

feat002

## Category

Feature implementation

## Difficulty

Medium

## Language

Python

## Problem description

An application needs a reusable, dependency-free in-memory key-value cache supporting per-entry and default time-to-live (TTL) expiration with deterministic clock injection for testing.

## Required functionality

1. Implement `TTLCache` in `ttl_cache.py`.
2. Store key-value pairs in per-instance memory (`set(key, value, ttl=None)`).
3. Support an optional configurable `default_ttl` in `__init__(default_ttl=None, clock=None)`.
4. Support an optional injectable `clock` callable returning monotonically increasing `float` seconds (defaulting to `time.monotonic` when omitted).
5. Support per-entry `ttl` overriding `default_ttl` for that entry.
6. Return `None` for missing or expired entries (and evict expired entries cleanly).
7. Update both the stored value and its expiration when overwriting an existing key.
8. Remove an entry cleanly with `delete(key)` without raising `KeyError` on missing keys.
9. Remove all entries with `clear()`.
10. Reject invalid or non-positive TTL values (`ttl <= 0`, `NaN`, `+inf`, `-inf`, `bool`, or non-numeric types) with `ValueError`.
11. Require hashable cache keys (using unhashable keys such as `list` raises `TypeError`).
12. Allow `None` to be stored as a valid cached value.

## Function or class interface

```python
class TTLCache:
    def __init__(
        self,
        default_ttl: float | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        ...

    def set(self, key: Hashable, value: object, ttl: float | None = None) -> None:
        ...

    def get(self, key: Hashable) -> object | None:
        ...

    def delete(self, key: Hashable) -> bool:
        ...

    def clear(self) -> None:
        ...
```

## Constraints

- Work only within the provided repository.
- Do not introduce external dependencies.
- Keep cache instances completely independent (no shared mutable class state).
- Do not hardcode outputs for individual test cases.

## Expected behaviour

- **TTL validation:** Whenever `default_ttl` (in `__init__`) or `ttl` (in `set`) is not `None`, it must be a finite numeric `int` or `float` (not `bool`) strictly greater than `0`. The following must raise `ValueError`:
  - `0` (zero)
  - Negative numbers
  - Boolean values (`True`, `False`)
  - Strings and other non-numeric values
  - `float("nan")` (`NaN`)
  - Positive and negative infinity (`float("inf")`, `float("-inf")`)
- **Hashable keys:** Cache keys must be hashable. Calling `set()`, `get()`, or `delete()` with an unhashable key (such as a `list`) raises `TypeError`.
- **Storing `None` values:** `None` may be stored as a cached value via `set(key, None)`. `get(key)` returns `None` both when the key is missing or expired and when the stored value itself is `None`. While live, `delete(key)` returns `True` even when the stored value was `None`.
- **Expiration boundary:** An entry stored at time `t0` with effective TTL `effective_ttl` has `expires_at = t0 + effective_ttl` (or `None` if both `ttl` and `default_ttl` are `None`).
  - While `clock() < expires_at`, `get(key)` returns the stored value.
  - When `clock() >= expires_at` (including the exact boundary `clock() == t0 + effective_ttl`), the entry is considered expired, removed from storage, and `get(key)` returns `None`.
- **Overwriting:** Calling `set(key, new_value, ttl=...)` replaces the previous value and recalculates `expires_at` from the current clock time and the new effective TTL (or `None` if both `ttl` and `default_ttl` are `None`).
- **Deletion:** `delete(key)` deletes a live entry and returns `True`; if the key does not exist or is already expired, it returns `False` cleanly without raising `KeyError`.
- **Clear:** `clear()` removes all stored keys and values.

## Acceptance criteria

- Entries expire deterministically at `t0 + effective_ttl` using an injected clock.
- `default_ttl` applies when `set(..., ttl=None)` is called and is overridden when `ttl` is supplied.
- Overwriting resets expiration; `delete` and `clear` remove entries cleanly.
- Non-positive (`<= 0`), `NaN`, infinite, boolean, or invalid TTLs raise `ValueError`.
- Unhashable keys raise `TypeError` across `set`, `get`, and `delete`.
- Storing `None` as a value is supported consistently with `get` and `delete`.
- Multiple `TTLCache` instances do not interfere with each other.
- All public tests pass without regressions.
