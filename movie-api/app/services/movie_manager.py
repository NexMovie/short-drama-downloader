import urllib.parse
import re
import math
import asyncio
from typing import List, Optional, Dict
from loguru import logger
from app.schemas.movie import (
    MovieContentResponse,
    PlatformInfo,
    MovieListItem,
    MovieListResponse,
    GenreItem,
    GenreListResponse,
    TrendingResponse
)
from app.services.shortflix import ShortFlixService
from app.services.reelshort import ReelShortService
from app.services.dramabox import DramaBoxService
from app.services.netshort import NetShortService
from app.services.shortmax import ShortMaxService
from app.services.goodshort import GoodShortService
from app.services.flextv import FlexTVService
from app.services.tencent import TencentService
from app.core.cache import cache

class MovieManager:
    """Unified service manager that dispatches scraping across all supported drama platforms."""

    def __init__(self):
        self.shortflix = ShortFlixService()
        self.reelshort = ReelShortService()
        self.dramabox = DramaBoxService()
        self.netshort = NetShortService()
        self.shortmax = ShortMaxService()
        self.goodshort = GoodShortService()
        self.flextv = FlexTVService()
        self.tencent = TencentService()

    def detect_platform(self, url: str) -> str:
        """Detect platform identifier from URL."""
        if not url:
            return "unknown"
        parsed = urllib.parse.urlparse(url.lower())
        domain = parsed.netloc
        full_url = url.lower()

        if "shortflix" in domain or "shortflix" in full_url:
            return "shortflix"
        elif "reelshort" in domain or "reelshort" in full_url:
            return "reelshort"
        elif "dramabox" in domain or "dramabox" in full_url:
            return "dramabox"
        elif "netshort" in domain or "netshort" in full_url:
            return "netshort"
        elif "shortmax" in domain or "shortmax" in full_url:
            return "shortmax"
        elif "goodshort" in domain or "goodshort" in full_url:
            return "goodshort"
        elif "flextv" in domain or "flextv" in full_url:
            return "flextv"
        elif "v.qq.com" in domain or "qq.com" in domain or "wetv.vip" in domain:
            return "tencent"
        return "unknown"

    async def get_movie_content(self, url: str, episode: Optional[int] = None) -> MovieContentResponse:
        """Fetch full movie content and episode streams from the appropriate provider."""
        if not url or not url.strip():
            raise ValueError("URL cannot be empty")

        url = url.strip()
        platform = self.detect_platform(url)

        logger.info(f"Dispatching URL to provider '{platform}': {url}")

        if platform == "shortflix":
            return await self.shortflix.get_movie_content(url)
        elif platform == "reelshort":
            return await self.reelshort.get_movie_content(url, episode=episode)
        elif platform == "dramabox":
            return await self.dramabox.get_movie_content(url)
        elif platform == "netshort":
            return await self.netshort.get_movie_content(url)
        elif platform == "shortmax":
            return await self.shortmax.get_movie_content(url)
        elif platform == "goodshort":
            return await self.goodshort.get_movie_content(url)
        elif platform == "flextv":
            return await self.flextv.get_movie_content(url)
        elif platform == "tencent":
            return await self.tencent.get_movie_content(url, episode=episode)
        else:
            supported = ", ".join([p.name for p in self.get_supported_platforms()])
            raise ValueError(
                f"Unsupported platform for URL '{url}'. Currently supported platforms: {supported}"
            )

    def get_supported_platforms(self) -> List[PlatformInfo]:
        """Return list of supported platforms and sample URLs."""
        return [
            PlatformInfo(
                id="reelshort",
                name="ReelShort",
                example_url="https://www.reelshort.com/en/full-episodes/the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7"
            ),
            PlatformInfo(
                id="shortflix",
                name="ShortFlix",
                example_url="https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
            ),
            PlatformInfo(
                id="dramabox",
                name="DramaBox",
                example_url="https://www.dramabox.com/drama/42000028173/Love-Is-A-Dangerous-Game"
            ),
            PlatformInfo(
                id="netshort",
                name="NetShort",
                example_url="https://netshort.com/episode/reborn-in-the-ice-infinite-upgrades-2101150470908960769"
            ),
            PlatformInfo(
                id="shortmax",
                name="ShortMax",
                example_url="https://www.shortmax.com/drama/the-muggle-kingpin-15738"
            ),
            PlatformInfo(
                id="goodshort",
                name="GoodShort",
                example_url="https://www.goodshort.com/drama/his-forgotten-wife-is-a-mafia-principessa-31001792583"
            ),
            PlatformInfo(
                id="flextv",
                name="FlexTV",
                example_url="https://www.flextv.cc/episodes/episode-1-awakening-of-the-shadow-king-r0OBpkAnXA"
            ),
            PlatformInfo(
                id="tencent",
                name="Tencent Video",
                example_url="https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html"
            )
        ]

    # ==================== LISTING, TRENDING & GENRES ====================

    async def get_all_movies(self, platform: Optional[str] = None) -> List[MovieListItem]:
        """Fetch merged list of catalog movies from requested platform(s)."""
        platform_key = platform.lower() if platform else "all"
        cache_key = f"catalog:all_movies:{platform_key}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        results: List[MovieListItem] = []

        services_to_fetch = []
        if platform_key in ["reelshort", "all"]:
            services_to_fetch.append(("ReelShort", self.reelshort.get_catalog_movies))
        if platform_key in ["shortflix", "all"]:
            services_to_fetch.append(("ShortFlix", self.shortflix.get_catalog_movies))
        if platform_key in ["dramabox", "all"]:
            services_to_fetch.append(("DramaBox", self.dramabox.get_catalog_movies))
        if platform_key in ["netshort", "all"]:
            services_to_fetch.append(("NetShort", self.netshort.get_catalog_movies))
        if platform_key in ["shortmax", "all"]:
            services_to_fetch.append(("ShortMax", self.shortmax.get_catalog_movies))
        if platform_key in ["goodshort", "all"]:
            services_to_fetch.append(("GoodShort", self.goodshort.get_catalog_movies))
        if platform_key in ["flextv", "all"]:
            services_to_fetch.append(("FlexTV", self.flextv.get_catalog_movies))

        # Run scrapers concurrently
        async def fetch_safe(name, coro):
            try:
                return await coro()
            except Exception as e:
                logger.error(f"Error fetching {name} catalog movies: {e}")
                return []

        gathered = await asyncio.gather(*[fetch_safe(name, fn) for name, fn in services_to_fetch])
        for items in gathered:
            results.extend(items)

        cache.set(cache_key, results, ttl=300)
        return results

    async def get_listing(
        self,
        page: int = 1,
        limit: int = 20,
        genre: Optional[str] = None,
        platform: Optional[str] = None,
        search: Optional[str] = None
    ) -> MovieListResponse:
        """Get paginated, filtered movie listing."""
        all_movies = await self.get_all_movies(platform=platform)

        filtered = all_movies

        # Filter by genre
        if genre and genre.strip():
            target_genre = genre.strip().lower()
            filtered = [
                m for m in filtered
                if any(target_genre in g.lower() or target_genre.replace("-", " ") in g.lower() for g in m.genres)
            ]

        # Filter by search term
        if search and search.strip():
            term = search.strip().lower()
            filtered = [
                m for m in filtered
                if term in m.title.lower() or term in (m.description or "").lower()
            ]

        total = len(filtered)
        page = max(1, page)
        limit = max(1, min(limit, 100))
        total_pages = max(1, math.ceil(total / limit))

        start = (page - 1) * limit
        end = start + limit
        paged_items = filtered[start:end]

        return MovieListResponse(
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
            genre=genre,
            platform=platform,
            items=paged_items
        )

    async def get_trending(
        self,
        limit: int = 15,
        platform: Optional[str] = None
    ) -> TrendingResponse:
        """Get trending/popular short drama movies."""
        all_movies = await self.get_all_movies(platform=platform)

        # Prioritize items flagged trending or with high views
        trending_items = [m for m in all_movies if m.is_trending]
        non_trending = [m for m in all_movies if not m.is_trending]

        combined = trending_items + non_trending
        selected = combined[:max(1, limit)]

        return TrendingResponse(
            total=len(selected),
            platform=platform,
            items=selected
        )

    async def get_genres(self, platform: Optional[str] = None) -> GenreListResponse:
        """Get all available genres with movie counts across platforms."""
        cache_key = f"catalog:genres:{platform or 'all'}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        all_movies = await self.get_all_movies(platform=platform)

        genre_stats: Dict[str, Dict[str, Any]] = {}
        for m in all_movies:
            for g in m.genres:
                clean_name = g.strip()
                if not clean_name or clean_name in ["All", "Male", "Female"]:
                    continue
                slug = re.sub(r'[^a-z0-9]+', '-', clean_name.lower()).strip('-')
                if slug not in genre_stats:
                    genre_stats[slug] = {
                        "name": clean_name,
                        "slug": slug,
                        "count": 0,
                        "platforms": set()
                    }
                genre_stats[slug]["count"] += 1
                genre_stats[slug]["platforms"].add(m.platform)

        # Sort by count descending
        sorted_genres = sorted(genre_stats.values(), key=lambda x: x["count"], reverse=True)
        genre_items = [
            GenreItem(
                name=g["name"],
                slug=g["slug"],
                count=g["count"],
                platforms=sorted(list(g["platforms"]))
            )
            for g in sorted_genres
        ]

        result = GenreListResponse(total=len(genre_items), genres=genre_items)
        cache.set(cache_key, result, ttl=600)
        return result

movie_manager = MovieManager()
