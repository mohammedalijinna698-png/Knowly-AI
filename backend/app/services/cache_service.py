import json
import time
from threading import Lock
from typing import Any, Dict, Optional, Tuple

from app.config import settings


class HybridCacheService:
    """Uses Redis when REDIS_URL is configured and reachable, with thread-safe in-memory TTL fallback."""

    def __init__(self) -> None:
        self._store: Dict[str, Tuple[float, str]] = {}
        self._lock = Lock()
        self._redis = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        if not settings.redis_url.strip():
            return None
        try:
            import redis  # type: ignore

            client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.5)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None
        return self._redis

    def backend_name(self) -> str:
        return "redis" if self._get_redis() is not None else "memory"

    def get(self, key: str) -> Optional[Any]:
        r = self._get_redis()
        if r is not None:
            try:
                raw = r.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception:
                pass
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, serialized = entry
            if now > expires_at:
                del self._store[key]
                return None
            return json.loads(serialized)

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        ttl = ttl_seconds if ttl_seconds is not None else settings.cache_ttl_seconds
        serialized = json.dumps(value, default=str)
        r = self._get_redis()
        if r is not None:
            try:
                r.setex(key, ttl, serialized)
                return
            except Exception:
                pass
        with self._lock:
            self._store[key] = (time.monotonic() + ttl, serialized)

    def delete(self, key: str) -> None:
        r = self._get_redis()
        if r is not None:
            try:
                r.delete(key)
            except Exception:
                pass
        with self._lock:
            self._store.pop(key, None)


cache_service = HybridCacheService()
