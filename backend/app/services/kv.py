"""Tiny async key-value layer over Redis with an in-process fallback.

`REDIS_URL=redis://...` uses real Redis (shared across API instances: rate limits, concurrency
counters, quota caches, one-time WebSocket tickets). `memory://` uses a single-process fallback so
the app runs with zero infrastructure in development and tests. Only the commands we need exist.
"""
import time
from typing import Protocol

from ..config import get_settings


class KV(Protocol):
    async def incrbyfloat(self, key: str, amount: float) -> float: ...
    async def incr(self, key: str) -> int: ...
    async def decr(self, key: str) -> int: ...
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ex: int | None = None) -> None: ...
    async def getdel(self, key: str) -> str | None: ...
    async def expire(self, key: str, seconds: int) -> None: ...
    async def delete(self, key: str) -> None: ...


class MemoryKV:
    def __init__(self) -> None:
        self._d: dict[str, tuple[str, float | None]] = {}

    def _live(self, key: str) -> str | None:
        item = self._d.get(key)
        if item is None:
            return None
        value, exp = item
        if exp is not None and exp <= time.monotonic():
            del self._d[key]
            return None
        return value

    def _put(self, key: str, value: str, keep_ttl: bool = True) -> None:
        exp = self._d[key][1] if keep_ttl and key in self._d else None
        self._d[key] = (value, exp)

    async def incrbyfloat(self, key: str, amount: float) -> float:
        new = float(self._live(key) or 0) + amount
        self._put(key, repr(new))
        return new

    async def incr(self, key: str) -> int:
        new = int(float(self._live(key) or 0)) + 1
        self._put(key, str(new))
        return new

    async def decr(self, key: str) -> int:
        new = int(float(self._live(key) or 0)) - 1
        self._put(key, str(new))
        return new

    async def get(self, key: str) -> str | None:
        return self._live(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self._d[key] = (value, time.monotonic() + ex if ex else None)

    async def getdel(self, key: str) -> str | None:
        value = self._live(key)
        self._d.pop(key, None)
        return value

    async def expire(self, key: str, seconds: int) -> None:
        if self._live(key) is not None:
            self._d[key] = (self._d[key][0], time.monotonic() + seconds)

    async def delete(self, key: str) -> None:
        self._d.pop(key, None)


class RedisKV:
    def __init__(self, url: str) -> None:
        import redis.asyncio as aioredis

        self._r = aioredis.from_url(url, decode_responses=True)

    async def incrbyfloat(self, key, amount): return float(await self._r.incrbyfloat(key, amount))
    async def incr(self, key): return int(await self._r.incr(key))
    async def decr(self, key): return int(await self._r.decr(key))
    async def get(self, key): return await self._r.get(key)
    async def set(self, key, value, ex=None): await self._r.set(key, value, ex=ex)
    async def getdel(self, key): return await self._r.getdel(key)
    async def expire(self, key, seconds): await self._r.expire(key, seconds)
    async def delete(self, key): await self._r.delete(key)


_kv: KV | None = None


def get_kv() -> KV:
    global _kv
    if _kv is None:
        url = get_settings().redis_url
        _kv = MemoryKV() if url.startswith("memory://") else RedisKV(url)
    return _kv


def reset_kv() -> None:
    global _kv
    _kv = None
