import re
import json
import httpx
from typing import Dict, Any, List, Optional, Set
from loguru import logger
from app.services.base import BaseMovieService
from app.schemas.movie import MovieContentResponse, EpisodeItem, MovieListItem
from app.core.cache import cache

class DramaBoxService(BaseMovieService):
    def __init__(self):
        super().__init__(platform_name="dramabox")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9"
        }

    # ==================== MOVIE CONTENT EXTRACTION ====================

    async def get_movie_content(self, url: str) -> MovieContentResponse:
        clean_url = url.strip()
        cache_key = f"movie:content:dramabox:{clean_url}"
        cached = cache.get(cache_key)
        if cached:
            logger.info(f"Returning cached DramaBox content for: {clean_url}")
            return cached

        logger.info(f"Scraping DramaBox drama from: {clean_url}")

        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            resp = await client.get(clean_url)
            html = resp.text

            title = "DramaBox Series"
            description = ""
            poster = None
            total_episodes = 0
            episodes: List[EpisodeItem] = []
            slug = None

            slug_match = re.search(r'/drama/\d+/([^/?#]+)', clean_url)
            if slug_match:
                slug = slug_match.group(1).lower()

            json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
            if json_match:
                try:
                    data = json.loads(json_match.group(1))
                    page_props = data.get("props", {}).get("pageProps", {})
                    book_info = page_props.get("bookInfo", {})
                    chapter_list = page_props.get("chapterList", [])

                    title = book_info.get("bookName") or title
                    description = book_info.get("introduction") or ""
                    poster = book_info.get("cover") or poster
                    total_episodes = book_info.get("chapterCount") or len(chapter_list)

                    for idx, ch in enumerate(chapter_list):
                        ep_num = ch.get("index", idx) + 1
                        ch_name = ch.get("name") or f"Episode {ep_num}"
                        mp4_url = ch.get("mp4")
                        ch_cover = ch.get("cover") or poster
                        dur_ms = ch.get("duration")
                        duration_sec = (dur_ms // 1000) if dur_ms else None

                        episodes.append(EpisodeItem(
                            episode_number=ep_num,
                            title=ch_name,
                            stream_url=mp4_url,
                            thumbnail=ch_cover,
                            duration=duration_sec,
                            quality="720p" if mp4_url and "720p" in mp4_url else None
                        ))
                except Exception as e:
                    logger.error(f"Error parsing DramaBox NEXT_DATA: {e}")

            # Meta tag fallback
            if title == "DramaBox Series":
                tm = re.search(r'<title>(.*?)</title>', html)
                if tm:
                    title = tm.group(1).replace("- DramaBox", "").strip()

            if not poster:
                im = re.search(r'<meta\s+property=["\x27]og:image["\x27]\s+content=["\x27](.*?)["\x27]', html)
                if im:
                    poster = im.group(1).strip()

            if not episodes:
                episodes.append(EpisodeItem(
                    episode_number=1,
                    title="Episode 1",
                    stream_url=None,
                    thumbnail=poster
                ))

            if not total_episodes:
                total_episodes = len(episodes)

            result = MovieContentResponse(
                platform=self.platform_name,
                title=title,
                slug=slug or re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-'),
                description=description,
                poster=poster,
                total_episodes=total_episodes,
                source_url=clean_url,
                episodes=episodes
            )
            cache.set(cache_key, result)
            return result

    # ==================== CATALOG LISTING EXTRACTION ====================

    async def get_catalog_movies(self) -> List[MovieListItem]:
        """Scrape drama movie listings from DramaBox homepage."""
        cache_key = "catalog:dramabox:movies"
        cached = cache.get(cache_key)
        if cached:
            return cached

        logger.info("Scraping DramaBox catalog movies...")
        movies: List[MovieListItem] = []
        seen = set()

        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                resp = await client.get("https://www.dramabox.com")
                if resp.status_code != 200:
                    return []

                json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', resp.text)
                if not json_match:
                    return []

                data = json.loads(json_match.group(1))
                page_props = data.get("props", {}).get("pageProps", {})

                raw_items = []
                for sec in page_props.get("smallData", []):
                    raw_items.extend(sec.get("items", []))
                for sec in page_props.get("bigList", []):
                    if isinstance(sec, list):
                        raw_items.extend(sec)
                    elif isinstance(sec, dict) and "items" in sec:
                        raw_items.extend(sec.get("items", []))

                for idx, item in enumerate(raw_items):
                    if not isinstance(item, dict):
                        continue
                    bid = str(item.get("bookId") or item.get("originalBookId") or "")
                    if not bid or bid in seen:
                        continue
                    seen.add(bid)

                    title = item.get("bookName") or item.get("name") or "DramaBox Drama"
                    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                    cover = item.get("cover")
                    desc = item.get("introduction") or ""

                    genres: List[str] = []
                    tags = item.get("tags") or []
                    labels = item.get("labels") or []
                    for t in tags + labels:
                        if isinstance(t, str) and t not in genres:
                            genres.append(t)
                    if not genres:
                        genres = ["Romance", "Billionaire"]

                    views = item.get("viewCountDisplay") or str(item.get("viewCount", "100K"))

                    movies.append(MovieListItem(
                        id=bid,
                        title=title,
                        slug=slug,
                        platform=self.platform_name,
                        thumbnail=cover,
                        episodes_count=item.get("chapterCount", 0),
                        description=desc,
                        genres=genres,
                        url=f"https://www.dramabox.com/drama/{bid}/{slug}",
                        views=views,
                        likes=f"{50 + idx * 5}K",
                        is_trending=idx < 8
                    ))

            cache.set(cache_key, movies, ttl=600)
            return movies

        except Exception as e:
            logger.error(f"DramaBox catalog scraping failed: {e}")
            return []
