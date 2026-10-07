import os
import time
from typing import Optional, Any
from loguru import logger

_memory_cache = {}
_memory_cache_expiry = {}

def get_redis():
    """Return Redis client if configured, otherwise None"""
    redis_host = os.getenv("REDIS_HOST")
    if not redis_host:
        return None
    try:
        import redis
        client = redis.Redis(
            host=redis_host,
            port=int(os.getenv("REDIS_PORT", 6379)),
            db=int(os.getenv("REDIS_DB", 0)),
            password=os.getenv("REDIS_PASSWORD") or None,
            decode_responses=True,
            socket_timeout=2
        )
        client.ping()
        return client
    except Exception as e:
        logger.warning(f"Redis not available, using in-memory cache: {e}")
        return None

def close_redis():
    pass

class RedisCache:
    @staticmethod
    def get(key: str) -> Optional[str]:
        r = get_redis()
        if r:
            try:
                return r.get(key)
            except Exception:
                pass
        
        now = time.time()
        if key in _memory_cache:
            exp = _memory_cache_expiry.get(key)
            if exp and now > exp:
                del _memory_cache[key]
                del _memory_cache_expiry[key]
                return None
            return _memory_cache[key]
        return None

    @staticmethod
    def set(key: str, value: str, expire: Optional[int] = None):
        r = get_redis()
        if r:
            try:
                r.set(key, value, ex=expire)
                return
            except Exception:
                pass

        _memory_cache[key] = value
        if expire:
            _memory_cache_expiry[key] = time.time() + expire
