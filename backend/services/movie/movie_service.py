import urllib.parse
from typing import List, Optional
from loguru import logger
from services.movie.movie_base import MovieContentResponse, PlatformInfo
from services.movie.shortflix_service import ShortFlixService
from services.movie.reelshort_service import ReelShortMovieService

class MovieService:
    def __init__(self):
        self.shortflix_service = ShortFlixService()
        self.reelshort_service = ReelShortMovieService()

    def detect_platform(self, url: str) -> str:
        """Detect platform name from URL"""
        parsed = urllib.parse.urlparse(url.lower())
        domain = parsed.netloc

        if "shortflix" in domain or "shortflix" in url.lower():
            return "shortflix"
        elif "reelshort" in domain or "reelshort" in url.lower():
            return "reelshort"
        return "unknown"

    async def get_movie_content(self, url: str, episode: Optional[int] = None) -> MovieContentResponse:
        """
        Unified method to fetch movie content and episode streaming links
        by automatically detecting the platform from the URL.
        """
        if not url or not url.strip():
            raise ValueError("URL cannot be empty")

        url = url.strip()
        platform = self.detect_platform(url)

        logger.info(f"Detected platform '{platform}' for URL: {url}")

        if platform == "shortflix":
            return await self.shortflix_service.get_movie_content(url)
        elif platform == "reelshort":
            return await self.reelshort_service.get_movie_content(url, episode=episode)
        else:
            raise ValueError(
                f"Unsupported platform for URL '{url}'. Currently supported platforms: ShortFlix, ReelShort"
            )

    def get_supported_platforms(self) -> List[PlatformInfo]:
        """List platforms supported by the movie content service"""
        return [
            PlatformInfo(
                id="shortflix",
                name="ShortFlix",
                example_url="https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
            ),
            PlatformInfo(
                id="reelshort",
                name="ReelShort",
                example_url="https://www.reelshort.com/en/full-episodes/the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7"
            )
        ]
