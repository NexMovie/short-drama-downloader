from typing import Optional, Dict, Any

class SettingObj:
    def __init__(self, config: Dict[str, Any]):
        self.config = config

class SettingService:
    def __init__(self, db=None):
        self.db = db

    def get_settings(self) -> SettingObj:
        return SettingObj({
            "browse_cache_duration": 300,
            "browse_cache_enabled": True
        })
