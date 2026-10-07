import json
from typing import List, Dict, Any, Optional
from loguru import logger
from redis_config import RedisCache
from database import SessionLocal
from services.setting.setting_service import SettingService

class BaseVideoService:
    def __init__(self, service_name: str):
        self.service_name = service_name
        # Note: Session should be managed carefully. For now, creating a local session.
        self._db = SessionLocal()
        self.setting_service = SettingService(self._db)

    def __del__(self):
        if hasattr(self, '_db'):
            self._db.close()

    def get_cache_duration(self) -> int:
        """Fetch cache duration from DB settings or return default 300s (5m)"""
        try:
            settings = self.setting_service.get_settings()
            if settings and settings.config:
                # User requested default 5min (300s)
                return int(settings.config.get("browse_cache_duration", 300))
        except Exception as e:
            logger.error(f"Failed to fetch cache duration from DB: {e}")
        return 300

    def is_cache_enabled(self) -> bool:
        """Fetch cache enabled/disabled from DB settings"""
        try:
            settings = self.setting_service.get_settings()
            if settings and settings.config:
                return settings.config.get("browse_cache_enabled", True)
        except Exception as e:
            logger.error(f"Failed to fetch cache status from DB: {e}")
        return True

    async def get_browse_list_cached(self, language: str = "English") -> List[Dict[str, Any]]:
        """Generic method to fetch from cache or scrape if missing/expired"""
        cache_key = f"video:browse:{self.service_name}:{language}:{getattr(self, 'cache_key_version', 'v1')}".lower()
        
        # 1. Try Cache
        if self.is_cache_enabled():
            try:
                cached_data = RedisCache.get(cache_key)
                if cached_data:
                    logger.debug(f"Cache hit for {self.service_name} ({language})")
                    return json.loads(cached_data)
            except Exception as e:
                logger.warning(f"Failed to read from cache: {e}")

        # 2. Cache Miss: Scrape
        logger.info(f"Cache miss for {self.service_name} ({language}). Executing scrape...")
        items = await self.scrape_browse_list(language)
        
        if items:
            # 3. Store in Cache
            try:
                duration = self.get_cache_duration()
                RedisCache.set(cache_key, json.dumps(items), expire=duration)
                logger.info(f"Successfully cached {len(items)} items for {self.service_name} ({language}) for {duration}s")
            except Exception as e:
                logger.warning(f"Failed to write to cache: {e}")
            
            # Note: The design is adaptable for direct DB storage here in the future
            # Example: self.sync_to_database(items)
            
        return items

    async def scrape_browse_list(self, language: str) -> List[Dict[str, Any]]:
        """Each service implementation must override this with their specific scraping logic"""
        raise NotImplementedError("Subclasses must implement scrape_browse_list")

    async def sync_to_database(self, items: List[Dict[str, Any]]):
        """Placeholder for future implementation to store directly in DB instead of just cache"""
        pass
