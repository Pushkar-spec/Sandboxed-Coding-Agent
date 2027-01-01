from collections.abc import Callable, Hashable


class TTLCache:
    """In-memory key-value cache supporting per-entry and default TTLs."""

    def __init__(
        self,
        default_ttl: float | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        raise NotImplementedError("TTLCache.__init__ is not implemented yet.")

    def set(self, key: Hashable, value: object, ttl: float | None = None) -> None:
        raise NotImplementedError("TTLCache.set is not implemented yet.")

    def get(self, key: Hashable) -> object | None:
        raise NotImplementedError("TTLCache.get is not implemented yet.")

    def delete(self, key: Hashable) -> bool:
        raise NotImplementedError("TTLCache.delete is not implemented yet.")

    def clear(self) -> None:
        raise NotImplementedError("TTLCache.clear is not implemented yet.")
