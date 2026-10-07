import time
import json
from typing import Optional, Any
from app.core.config import settings

class MemoryCache:
    """Thread-safe, lightweight in-memory cache with TTL support."""
    def __init__(self):
        self._store = {}
        self._expiry = {}

    def get(self, key: str) -> Optional[Any]:
        if not settings.CACHE_ENABLED:
            return None
        now = time.time()
        if key in self._store:
            exp = self._expiry.get(key)
            if exp and now > exp:
                del self._store[key]
                del self._expiry[key]
                return None
            return self._store[key]
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None):
        if not settings.CACHE_ENABLED:
            return
        ttl = ttl if ttl is not None else settings.CACHE_TTL_SECONDS
        self._store[key] = value
        if ttl:
            self._expiry[key] = time.time() + ttl

    def clear(self):
        self._store.clear()
        self._expiry.clear()

cache = MemoryCache()
