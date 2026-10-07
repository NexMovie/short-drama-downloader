from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from app.schemas.movie import MovieContentResponse

class BaseMovieService(ABC):
    """Abstract base class for all platform-specific movie scrapers."""

    def __init__(self, platform_name: str):
        self.platform_name = platform_name

    @abstractmethod
    async def get_movie_content(self, url: str) -> MovieContentResponse:
        """Extract movie/drama metadata and episode streaming links."""
        pass
