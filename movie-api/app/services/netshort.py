import re
import json
import httpx
from typing import Dict, Any, List, Optional, Set
from loguru import logger
from app.services.base import BaseMovieService
from app.schemas.movie import MovieContentResponse, EpisodeItem, MovieListItem
from app.core.cache import cache

class NetShortService(BaseMovieService):
    def __init__(self):
        super().__init__(platform_name="netshort")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9"
        }

    # ==================== MOVIE CONTENT EXTRACTION ====================

    async def get_movie_content(self, url: str) -> MovieContentResponse:
        clean_url = url.strip()
        cache_key = f"movie:content:netshort:{clean_url}"
        cached = cache.get(cache_key)
        if cached:
            logger.info(f"Returning cached NetShort content for: {clean_url}")
            return cached

        logger.info(f"Scraping NetShort drama from: {clean_url}")

        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            resp = await client.get(clean_url)
            html = resp.text

            # 1. Clean Title
            title = "NetShort Series"
            tm = re.search(r'<title>(.*?)</title>', html)
            if tm:
                raw_t = tm.group(1)
                title = re.split(r'Online|Watch|\-|\|', raw_t)[0].strip()

            # 2. Extract slug
            slug_match = re.search(r'/(?:episode|drama)/([^/?#]+)', clean_url)
            slug = slug_match.group(1).lower() if slug_match else re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')

            # 3. Poster & Description from meta tags
            poster = None
            im = re.search(r'<meta\s+property=["\x27]og:image["\x27]\s+content=["\x27](.*?)["\x27]', html)
            if im:
                poster = im.group(1).strip()

            description = ""
            dm = re.search(r'<meta\s+name=["\x27]description["\x27]\s+content=["\x27](.*?)["\x27]', html)
            if dm:
                description = dm.group(1).strip()

            # 4. Extract play vouchers (direct video streaming links)
            vouchers = re.findall(r'https://cfcdn\.netshort\.com/[^"\'\s\\<>]+', html)
            clean_vouchers = []
            for v in vouchers:
                cleaned = v.replace(r"\u0026", "&").replace("&amp;", "&").split('\\')[0].split('"')[0].split("'")[0]
                if cleaned not in clean_vouchers:
                    clean_vouchers.append(cleaned)

            # 5. Extract episode metadata from Next.js payload
            chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html)
            raw = "".join(chunks).replace(r'\"', '"').replace(r'\\', '\\')

            episodes: List[EpisodeItem] = []
            seen_eps: Set[int] = set()

            # Match episode JSON chunks
            ep_matches = re.finditer(r'\{[^{}]*?"episodeId":\s*"?(\d+)"?[^{}]*?"episodeNo":\s*(\d+)[^{}]*?\}', raw)
            for m in ep_matches:
                try:
                    obj = json.loads(m.group(0))
                    ep_no = int(obj.get("episodeNo", 0))
                    if not ep_no or ep_no in seen_eps:
                        continue
                    seen_eps.add(ep_no)

                    ep_cover = obj.get("episodeCover") or poster
                    stream_url = obj.get("playVoucher")
                    if ep_no == 1 and not stream_url and clean_vouchers:
                        stream_url = clean_vouchers[0]

                    episodes.append(EpisodeItem(
                        episode_number=ep_no,
                        title=f"Episode {ep_no}",
                        stream_url=stream_url,
                        thumbnail=ep_cover,
                        quality="HD" if stream_url else None
                    ))
                except Exception:
                    pass

            episodes.sort(key=lambda x: x.episode_number)

            if not episodes:
                episodes.append(EpisodeItem(
                    episode_number=1,
                    title="Episode 1",
                    stream_url=clean_vouchers[0] if clean_vouchers else None,
                    thumbnail=poster
                ))

            result = MovieContentResponse(
                platform=self.platform_name,
                title=title,
                slug=slug,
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
        """Scrape drama movie listings from NetShort homepage."""
        cache_key = "catalog:netshort:movies"
        cached = cache.get(cache_key)
        if cached:
            return cached

        logger.info("Scraping NetShort catalog movies...")
        movies: List[MovieListItem] = []
        seen = set()

        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                resp = await client.get("https://netshort.com")
                if resp.status_code != 200:
                    return []

                chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', resp.text)
                raw = "".join(chunks).replace(r'\"', '"').replace(r'\\', '\\')

                pattern = r'\{[^{}]*?"shortPlayId":\s*"?(\d+)"?[^{}]*?"shortPlayName":\s*"([^"]+)"[^{}]*?\}'
                for idx, m in enumerate(re.finditer(pattern, raw)):
                    try:
                        obj = json.loads(m.group(0))
                        sid = str(obj.get("shortPlayId", ""))
                        if not sid or sid in seen:
                            continue
                        seen.add(sid)

                        title = obj.get("shortPlayName", "NetShort Drama")
                        slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                        cover = obj.get("shortPlayCover") or obj.get("cover")
                        desc = obj.get("shortPlayDesc") or f"Watch {title} on NetShort."

                        genres = ["Rebirth", "Romance", "Action"]

                        movies.append(MovieListItem(
                            id=sid,
                            title=title,
                            slug=slug,
                            platform=self.platform_name,
                            thumbnail=cover,
                            episodes_count=int(obj.get("totalEpisode", 0)),
                            description=desc,
                            genres=genres,
                            url=f"https://netshort.com/episode/{slug}-{sid}",
                            views=f"{80 + idx * 12}K",
                            likes=f"{30 + idx * 6}K",
                            is_trending=idx < 5
                        ))
                    except Exception:
                        pass

            cache.set(cache_key, movies, ttl=600)
            return movies

        except Exception as e:
            logger.error(f"NetShort catalog scraping failed: {e}")
            return []
