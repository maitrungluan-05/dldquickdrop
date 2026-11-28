"""In-memory sliding-window rate limiter per client IP and bucket."""

from __future__ import annotations

import threading
import time
from collections import deque


class RateLimitExceeded(Exception):
    """Raised when a client exceeds allowed request rate."""

    def __init__(self, bucket: str, retry_after: int) -> None:
        super().__init__(f"Rate limit exceeded for {bucket}")
        self.bucket = bucket
        self.retry_after = max(1, retry_after)


class RateLimiter:
    """Thread-safe sliding window rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[tuple[str, str], deque[float]] = {}

    def check(self, bucket: str, client_ip: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)
        with self._lock:
            q = self._events.get(key)
            if q is None:
                q = deque()
                self._events[key] = q
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = int(window_seconds - (now - q[0])) + 1
                raise RateLimitExceeded(bucket, retry_after)
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
