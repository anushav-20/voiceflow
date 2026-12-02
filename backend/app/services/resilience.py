"""Retry with exponential backoff + jitter, and a per-provider circuit breaker.

Why both: retries absorb brief blips (429/5xx/timeouts). When a provider is really down, retrying
every request makes things worse, so after N consecutive exhausted calls the breaker opens and calls
fail fast for a cool-down period; then one probe is allowed (half-open) to test recovery.
"""
import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx

from ..config import get_settings
from . import metrics

T = TypeVar("T")


class ProviderError(Exception):
    def __init__(self, message: str, *, retryable: bool = False, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


class CircuitOpenError(ProviderError):
    def __init__(self, provider: str):
        super().__init__(f"{provider} circuit is open", retryable=False)


class CircuitBreaker:
    def __init__(self, name: str, threshold: int, reset_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.name, self.threshold, self.reset_seconds, self._clock = name, threshold, reset_seconds, clock
        self.failures = 0
        self.opened_at: float | None = None
        self._probe_in_flight = False

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half_open" if self._clock() - self.opened_at >= self.reset_seconds else "open"

    def allow(self) -> bool:
        state = self.state
        if state == "closed":
            return True
        if state == "half_open" and not self._probe_in_flight:
            self._probe_in_flight = True  # exactly one probe request
            return True
        return False

    def success(self) -> None:
        self.failures, self.opened_at, self._probe_in_flight = 0, None, False
        metrics.BREAKER_STATE.labels(self.name).set(0)

    def failure(self) -> None:
        self._probe_in_flight = False
        self.failures += 1
        if self.failures >= self.threshold or self.opened_at is not None:
            self.opened_at = self._clock()
            metrics.BREAKER_STATE.labels(self.name).set(1)


_breakers: dict[str, CircuitBreaker] = {}


def get_breaker(provider: str) -> CircuitBreaker:
    if provider not in _breakers:
        s = get_settings()
        _breakers[provider] = CircuitBreaker(provider, s.breaker_failure_threshold, s.breaker_reset_seconds)
    return _breakers[provider]


def reset_breakers() -> None:
    _breakers.clear()


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, ProviderError):
        return exc.retryable
    return isinstance(exc, (httpx.TransportError, asyncio.TimeoutError, TimeoutError))


async def call_provider(
    provider: str,
    operation: str,
    fn: Callable[[], Awaitable[T]],
    *,
    retries: int | None = None,
    base_delay: float = 0.25,
    max_delay: float = 4.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    s = get_settings()
    retries = s.provider_max_retries if retries is None else retries
    breaker = get_breaker(provider)
    if not breaker.allow():
        metrics.PROVIDER_CALLS.labels(provider, operation, "circuit_open").inc()
        raise CircuitOpenError(provider)

    last: BaseException | None = None
    for attempt in range(retries + 1):
        started = time.perf_counter()
        try:
            result = await asyncio.wait_for(fn(), timeout=s.provider_timeout_seconds)
        except Exception as exc:  # noqa: BLE001 - classified below
            elapsed = time.perf_counter() - started
            metrics.PROVIDER_LATENCY.labels(provider, operation).observe(elapsed)
            last = exc
            if not _is_retryable(exc):
                metrics.PROVIDER_CALLS.labels(provider, operation, "client_error").inc()
                breaker.success()  # a 4xx proves the provider is reachable
                raise exc if isinstance(exc, ProviderError) else ProviderError(str(exc)) from exc
            metrics.PROVIDER_CALLS.labels(provider, operation, "error").inc()
            metrics.note_provider_error(provider, operation, repr(exc))
            if attempt < retries:
                metrics.PROVIDER_RETRIES.labels(provider, operation).inc()
                delay = min(max_delay, base_delay * (2 ** attempt))
                await sleep(delay * (0.5 + random.random() / 2))  # equal jitter
                continue
        else:
            metrics.PROVIDER_LATENCY.labels(provider, operation).observe(time.perf_counter() - started)
            metrics.PROVIDER_CALLS.labels(provider, operation, "ok").inc()
            breaker.success()
            return result

    breaker.failure()
    raise ProviderError(f"{provider}.{operation} failed after {retries + 1} attempts: {last!r}", retryable=False)
