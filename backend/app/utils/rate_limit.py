import time
from collections import defaultdict, deque
from threading import Lock
from typing import Callable, Deque, Dict, Tuple

from fastapi import HTTPException, Request, status

from app.config import settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter per (bucket, client_key)."""

    def __init__(self) -> None:
        self._hits: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, bucket: str, client_key: str, limit: int, window_seconds: int = 60) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_key)

        with self._lock:
            queue = self._hits[key]
            while queue and queue[0] <= cutoff:
                queue.popleft()

            if len(queue) >= limit:
                retry_after = max(1, int(window_seconds - (now - queue[0])) + 1)
                return False, retry_after

            queue.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def _extract_client_key(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(bucket: str, limit_getter: Callable[[], int], window_seconds: int = 60):
    """FastAPI dependency enforcing a per-minute sliding-window rate limit."""

    def dependency(request: Request) -> None:
        if not settings.rate_limit_enabled:
            return

        limit = limit_getter()
        client_key = _extract_client_key(request)
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            # Differentiate authenticated callers behind shared NATs by token prefix
            client_key = f"{client_key}:{auth_header[7:23]}"

        allowed, retry_after = rate_limiter.check(
            bucket=bucket,
            client_key=client_key,
            limit=limit,
            window_seconds=window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {bucket}. Please retry in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
