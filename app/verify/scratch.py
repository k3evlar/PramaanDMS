"""Short-lived storage for the files of a public check (Phase 23).

A photo sent to the public page is kept only as long as its check needs: the API puts it here with a time
limit, the worker reads it, and deletes it when the check ends (whatever the result). Nothing is written to
the evidence storage, and no custody event or database row holds the file. In the stack this is the Valkey
the task queue already uses (password protected, internal network only); it is not a place for evidence.
If a check is rerun by staff after the file is gone, the rerun says so. Decision D189.
"""

from __future__ import annotations

import threading
import time
from typing import Protocol


class ScratchStore(Protocol):
    def put(self, key: str, data: bytes, ttl_seconds: int) -> None: ...
    def get(self, key: str) -> bytes | None: ...
    def delete(self, key: str) -> None: ...


class ValkeyScratch:
    def __init__(self, url: str) -> None:
        import redis

        self._r = redis.Redis.from_url(url, socket_timeout=5, socket_connect_timeout=3)

    def put(self, key: str, data: bytes, ttl_seconds: int) -> None:
        self._r.set(f"pramaan:scratch:{key}", data, ex=ttl_seconds)

    def get(self, key: str) -> bytes | None:
        v = self._r.get(f"pramaan:scratch:{key}")
        return bytes(v) if v is not None else None  # type: ignore[arg-type]

    def delete(self, key: str) -> None:
        self._r.delete(f"pramaan:scratch:{key}")


class InMemoryScratch:
    """Test stand-in with the same time limit."""

    def __init__(self) -> None:
        self._d: dict[str, tuple[bytes, float]] = {}
        self._lock = threading.Lock()

    def put(self, key: str, data: bytes, ttl_seconds: int) -> None:
        with self._lock:
            self._d[key] = (data, time.monotonic() + ttl_seconds)

    def get(self, key: str) -> bytes | None:
        with self._lock:
            item = self._d.get(key)
            if item is None or item[1] < time.monotonic():
                self._d.pop(key, None)
                return None
            return item[0]

    def delete(self, key: str) -> None:
        with self._lock:
            self._d.pop(key, None)

    def keys(self) -> list[str]:
        with self._lock:
            return sorted(self._d)
