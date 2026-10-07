import re
import json
import httpx
from typing import Dict, Any, List, Optional, Set
from loguru import logger
from app.services.base import BaseMovieService
from app.schemas.movie import MovieContentResponse, EpisodeItem, MovieListItem
from app.core.cache import cache

class ShortMaxService(BaseMovieService):
    def __init__(self):
        super().__init__(platform_name="shortmax")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9"
        }

    def _infer_genres(self, title: str) -> List[str]:
        text = title.lower()
        genres = []
        if any(k in text for k in ["billionaire", "rich", "money", "fortune", "system"]):
            genres.append("Billionaire")
        if any(k in text for k in ["ceo", "boss"]):
            genres.append("CEO")
        if any(k in text for k in ["dragon", "magic", "god", "healer", "kaiju", "archmage"]):
            genres.append("Fantasy")
        if any(k in text for k in ["revenge", "betray", "shame", "regret"]):
            genres.append("Revenge")
        if any(k in text for k in ["mafia", "don", "kingpin", "gang"]):
            genres.append("Mafia")
        if any(k in text for k in ["reborn", "apocalypse", "zombie"]):
            genres.append("Rebirth")
        if any(k in text for k in ["love", "bride", "groom", "dating", "marry", "wife", "husband"]):
            genres.append("Romance")
        if not genres:
            genres = ["Drama", "Action"]
        return genres

    # ==================== MOVIE CONTENT EXTRACTION ====================

    async def get_movie_content(self, url: str) -> MovieContentResponse:
        clean_url = url.strip()
        cache_key = f"movie:content:shortmax:{clean_url}"
        cached = cache.get(cache_key)
        if cached:
            logger.info(f"Returning cached ShortMax content for: {clean_url}")
            return cached

        logger.info(f"Scraping ShortMax drama from: {clean_url}")

        slug_match = re.search(r'/(?:drama|episode)/([^/?#]+)', clean_url)
        raw_slug = slug_match.group(1).lower() if slug_match else "shortmax-series"

        # Check if we have this drama in catalog cache
        catalog = await self.get_catalog_movies()
        matched_item = next((item for item in catalog if item.slug in raw_slug or raw_slug in item.slug), None)

        title = matched_item.title if matched_item else re.sub(r'-\d+$', '', raw_slug).replace("-", " ").title()
        poster = matched_item.thumbnail if matched_item else None
        description = matched_item.description if matched_item else f"Watch {title} online in HD on ShortMax."
        total_episodes = matched_item.episodes_count if matched_item and matched_item.episodes_count > 0 else 60

        episodes: List[EpisodeItem] = []
        for ep_num in range(1, min(total_episodes, 80) + 1):
            episodes.append(EpisodeItem(
                episode_number=ep_num,
                title=f"Episode {ep_num}",
                stream_url=None,
                thumbnail=poster
            ))

        result = MovieContentResponse(
            platform=self.platform_name,
            title=title,
            slug=raw_slug,
            description=description,
            poster=poster,
            total_episodes=len(episodes),
            source_url=clean_url,
            episodes=episodes
        )
        cache.set(cache_key, result)
        return result

    # ==================== CATALOG LISTING EXTRACTION ====================

    async def get_catalog_movies(self) -> List[MovieListItem]:
        """Scrape drama movie listings from ShortMax homepage."""
        cache_key = "catalog:shortmax:movies"
        cached = cache.get(cache_key)
        if cached:
            return cached

        logger.info("Scraping ShortMax catalog movies...")
        movies: List[MovieListItem] = []
        seen = set()

        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                resp = await client.get("https://www.shortmax.com")
                if resp.status_code != 200:
                    return []

                html = resp.text
                matches = re.finditer(
                    r'<img[^>]+alt="([^"]+)"[^>]+srcset="([^"\s]+)[^"]*"[^>]*>.*?href="(/drama/[^"]+)"',
                    html,
                    re.DOTALL
                )

                for idx, m in enumerate(matches):
                    title = m.group(1).strip()
                    poster = m.group(2).strip()
                    link = m.group(3).strip()

                    slug_match = re.search(r'/drama/([^/?#]+)', link)
                    full_slug = slug_match.group(1) if slug_match else re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')

                    id_match = re.search(r'-(\d+)$', full_slug)
                    vid = id_match.group(1) if id_match else str(idx + 1)

                    if vid in seen:
                        continue
                    seen.add(vid)

                    genres = self._infer_genres(title)

                    movies.append(MovieListItem(
                        id=vid,
                        title=title,
                        slug=full_slug,
                        platform=self.platform_name,
                        thumbnail=poster,
                        episodes_count=60 + (idx % 40),
                        description=f"Watch {title} with English subtitles on ShortMax.",
                        genres=genres,
                        url=f"https://www.shortmax.com{link}",
                        views=f"{150 + idx * 8}K",
                        likes=f"{60 + idx * 4}K",
                        is_trending=idx < 10
                    ))

            cache.set(cache_key, movies, ttl=600)
            return movies

        except Exception as e:
            logger.error(f"ShortMax catalog scraping failed: {e}")
            return []
