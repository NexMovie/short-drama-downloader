from typing import Optional, Dict, Any

class SoraWatermarkService:
    def __init__(self, proxy_file: Optional[str] = None):
        self.proxy_file = proxy_file

    def remove_watermark(self, share_link: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": "Sora watermark service not configured in this environment"
        }
