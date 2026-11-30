"""Rate limiting behind a small interface.

``limiter.check(key, limit, window_seconds)`` raises a 429 ``AppError`` (with a
``Retry-After`` header) once ``key`` has used its allowance. Counting is done by a
``RateLimitBackend``:

- ``InMemoryBackend`` (default, ``RATE_LIMIT_BACKEND=memory``): sliding window in
  this process. Correct for one API process; with N instances each allows the
  full limit, so the effective limit is N times higher.
- A shared store (Redis/Memorystore, or a PostgreSQL table) plugs in by
  implementing ``hit()`` and ``reset()`` and installing it at start-up with
  ``limiter.use(MyBackend(...))`` (see docs/DEPLOYMENT_GUIDE.md, "Rate limits").
  A failing backend fails open (the request is allowed and a warning is logged),
  so a cache outage never takes the enquiry form down.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from fastapi import Request

from .config import Settings, get_settings
from .errors import AppError

logger = logging.getLogger("handlooms.ratelimit")
MAX_KEY_LENGTH = 64  # also the width of audit_logs.ip_address


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0


class RateLimitBackend(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        """Record one request for `key` and say whether it is within `limit` per window."""
        ...

    def reset(self) -> None: ...


class InMemoryBackend:
    """Sliding-window counter for a single process (thread-safe)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, max_keys: int = 10_000) -> None:
        self._clock = clock
        self._max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._windows: dict[str, int] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            self._windows[key] = window_seconds
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return RateLimitDecision(False, max(1, math.ceil(window_seconds - (now - hits[0]))))
            hits.append(now)
            if len(self._hits) > self._max_keys:
                self._prune(now)
            return RateLimitDecision(True)

    def _prune(self, now: float) -> None:
        for key, hits in list(self._hits.items()):
            if not hits or now - hits[-1] > self._windows.get(key, 0):
                del self._hits[key]
                self._windows.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._windows.clear()

    def __len__(self) -> int:
        return len(self._hits)


class RateLimiter:
    def __init__(self, backend: RateLimitBackend | None = None) -> None:
        self.backend: RateLimitBackend = backend or InMemoryBackend()

    def use(self, backend: RateLimitBackend) -> None:
        self.backend = backend

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        try:
            decision = self.backend.hit(key, limit, window_seconds)
        except Exception:
            logger.warning("Rate limit backend failed; allowing the request", exc_info=True)
            return
        if not decision.allowed:
            raise AppError(
                429,
                "rate_limited",
                "Too many requests. Please try again later.",
                headers={"Retry-After": str(decision.retry_after_seconds)},
            )

    def reset(self) -> None:
        self.backend.reset()


def build_backend(settings: Settings) -> RateLimitBackend:
    if settings.rate_limit_backend == "memory":
        return InMemoryBackend()
    raise ValueError(f"Unknown RATE_LIMIT_BACKEND {settings.rate_limit_backend!r}")


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    """The caller's address, used as the rate-limit key and in the audit log.

    TRUSTED_PROXY_HOPS=N takes the N-th X-Forwarded-For entry from the right (the
    address seen by the outermost trusted proxy); entries further left are
    client-supplied and can be forged. 0 ignores the header. Unset keeps the
    original behaviour (first entry).
    """
    peer = request.client.host if request.client else "unknown"
    forwarded = [
        part.strip()
        for header in request.headers.getlist("x-forwarded-for")
        for part in header.split(",")
        if part.strip()
    ]
    hops = get_settings().trusted_proxy_hops
    if not forwarded or hops == 0:
        ip = peer
    elif hops is None:
        ip = forwarded[0]
    else:
        ip = forwarded[-hops] if len(forwarded) >= hops else forwarded[0]
    return ip[:MAX_KEY_LENGTH]
