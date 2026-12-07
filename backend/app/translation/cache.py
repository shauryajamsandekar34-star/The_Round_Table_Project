from collections import OrderedDict
import time
from typing import Optional


class BoundedTTLCache:
    """Bounded in-memory LRU + TTL cache to prevent unbounded memory growth."""

    def __init__(self, max_size: int = 5000, ttl_seconds: int = 3600) -> None:
        self.max_size = max(1, max_size)
        self.ttl_seconds = max(1, ttl_seconds)
        self._store: OrderedDict[str, tuple[float, str]] = OrderedDict()

    def get(self, key: str) -> Optional[str]:
        entry = self._store.get(key)
        if entry is None:
            return None

        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None

        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: str) -> None:
        expires_at = time.monotonic() + self.ttl_seconds
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = (expires_at, value)
        while len(self._store) > self.max_size:
            self._store.popitem(last=False)

    def __len__(self) -> int:
        return len(self._store)
