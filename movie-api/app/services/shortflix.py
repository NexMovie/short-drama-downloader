import re
import json
import httpx
from typing import Dict, Any, List, Optional
from loguru import logger
from app.services.base import BaseMovieService
from app.schemas.movie import MovieContentResponse, EpisodeItem, MovieListItem
from app.core.cache import cache

class ShortFlixService(BaseMovieService):
    def __init__(self):
        super().__init__(platform_name="shortflix")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,id;q=0.8"
        }

    def _infer_genres(self, title: str, desc: str = "") -> List[str]:
        """Infer drama genres based on title and description keywords."""
        text = f"{title} {desc}".lower()
        genres = []
        kw_map = {
            "CEO": ["ceo", "boss", "executive"],
            "Billionaire": ["billionaire", "rich", "tycoon", "wealthy"],
            "Mafia": ["mafia", "don", "gangster", "cartel", "mob"],
            "Werewolf & Shifter": ["werewolf", "alpha", "luna", "shifter", "wolf", "pack"],
            "Romance": ["love", "kiss", "bride", "marriage", "lover", "affair", "relationship", "passion"],
            "Revenge": ["revenge", "regret", "payback", "betrayal"],
            "Fantasy & Demon": ["demon", "cat", "magic", "reborn", "rebirth", "reincarnation"],
            "Family Drama": ["family", "brother", "sister", "husband", "wife", "mother", "father"],
            "Secret Identity": ["secret", "hidden", "imposter", "identity", "undercover"]
        }
        for g, kws in kw_map.items():
            if any(kw in text for kw in kws):
                genres.append(g)
        if not genres:
            genres.append("Romance & Drama")
        return genres

    # ==================== MOVIE CONTENT EXTRACTION ====================

    async def get_movie_content(self, url: str) -> MovieContentResponse:
        clean_url = url.strip()
        cache_key = f"movie:content:shortflix:{clean_url}"
        cached = cache.get(cache_key)
        if cached:
            logger.info(f"Returning cached ShortFlix content for: {clean_url}")
            return cached

        # Extract series slug
        slug_match = re.search(r"/videos/([^/?#]+)", clean_url)
        series_slug = slug_match.group(1) if slug_match else "shortflix_series"

        # Base series URL (without episode suffix)
        base_drama_url = re.sub(r"/episode-\d+.*", "", clean_url)
        logger.info(f"Scraping ShortFlix drama: {series_slug} from {base_drama_url}")

        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            resp = await client.get(base_drama_url)
            html = resp.text

            title = None
            description = None
            poster = None

            # 1. Parse JSON-LD structured data
            schema_matches = re.findall(r'<script type=["\x27]application/ld\+json["\x27]>(.*?)</script>', html, re.DOTALL)
            for sm in schema_matches:
                try:
                    sd = json.loads(sm.strip())
                    graph = sd.get("@graph", [sd]) if isinstance(sd, dict) else []
                    for item in graph:
                        if item.get("@type") in ["WebPage", "Movie", "VideoObject"]:
                            title = title or item.get("name")
                            description = description or item.get("description")
                            img = item.get("image")
                            if isinstance(img, dict):
                                poster = poster or img.get("url")
                            elif isinstance(img, str):
                                poster = poster or img
                except Exception:
                    pass

            # Meta tags fallback
            if not title:
                tm = re.search(r"<title>(.*?)</title>", html)
                if tm:
                    raw_title = tm.group(1).split(" - ")[0].strip()
                    title = re.sub(r"^(Tonton|Watch)\s+", "", raw_title).strip()

            if not description:
                dm = re.search(r'<meta\s+name=["\x27]description["\x27]\s+content=["\x27](.*?)["\x27]', html)
                if dm:
                    description = dm.group(1).strip()

            if not poster:
                im = re.search(r'<meta\s+property=["\x27]og:image["\x27]\s+content=["\x27](.*?)["\x27]', html)
                if im:
                    poster = im.group(1).strip()

            # 2. Extract m3u8 streams
            all_links = re.findall(r'https?[:\\u002f]+[^\s"\'\\<>]*\.m3u8[^\s"\'\\<>]*', html)
            clean_links = [l.replace(r"\u002f", "/").replace(r"\/", "/").replace("\\", "") for l in all_links]

            ep_map: Dict[int, str] = {}
            for link in clean_links:
                match = re.search(r"/[0-9a-f]{16}/(\d{1,3})/", link) or re.search(r"/(\d{1,3})/(?:[a-zA-Z_]+)/[0-9]+p/", link)
                if match:
                    ep_num = int(match.group(1))
                    if ep_num not in ep_map:
                        ep_map[ep_num] = link

            # 3. Fetch episode 1 page for metadata (titles, durations, thumbnails)
            ep1_url = f"{base_drama_url.rstrip('/')}/episode-1"
            episode_meta_dict: Dict[int, Dict[str, Any]] = {}

            try:
                ep1_resp = await client.get(ep1_url)
                if ep1_resp.status_code == 200:
                    ep1_html = ep1_resp.text

                    # Additional m3u8 links found on ep1
                    ep1_links = re.findall(r'https?[:\\u002f]+[^\s"\'\\<>]*\.m3u8[^\s"\'\\<>]*', ep1_html)
                    for l in ep1_links:
                        clean_l = l.replace(r"\u002f", "/").replace(r"\/", "/").replace("\\", "")
                        match = re.search(r"/[0-9a-f]{16}/(\d{1,3})/", clean_l) or re.search(r"/(\d{1,3})/(?:[a-zA-Z_]+)/[0-9]+p/", clean_l)
                        if match:
                            ep_num = int(match.group(1))
                            if ep_num not in ep_map:
                                ep_map[ep_num] = clean_l

                    # Extract episode objects from Next.js payload
                    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', ep1_html)
                    full_text = "".join(chunks).replace(r'\"', '"').replace(r'\\', '\\')

                    ep_obj_matches = re.finditer(r'\{[^{}]*?"episodeNumber":\s*(\d+)[^{}]*?\}', full_text)
                    for m in ep_obj_matches:
                        try:
                            ep_data = json.loads(m.group(0))
                            num = int(ep_data.get("episodeNumber"))
                            if num not in episode_meta_dict:
                                episode_meta_dict[num] = ep_data
                        except Exception:
                            pass
            except Exception as e:
                logger.debug(f"ShortFlix episode-1 metadata lookup: {e}")

            # 4. Assemble episodes
            ep_numbers = set(ep_map.keys()) | set(episode_meta_dict.keys())
            if not ep_numbers:
                ep_numbers = {1}

            episodes: List[EpisodeItem] = []
            for ep_num in sorted(ep_numbers):
                meta = episode_meta_dict.get(ep_num, {})
                ep_title = meta.get("title") or f"Episode {ep_num}"
                ep_thumb = meta.get("thumbnailUrl") or poster
                duration = meta.get("duration")
                stream_url = ep_map.get(ep_num)

                quality = None
                if stream_url:
                    q_match = re.search(r'/([0-9]+p)/', stream_url)
                    if q_match:
                        quality = q_match.group(1)

                episodes.append(EpisodeItem(
                    episode_number=ep_num,
                    title=ep_title,
                    stream_url=stream_url,
                    thumbnail=ep_thumb,
                    duration=duration,
                    quality=quality
                ))

            final_title = title or series_slug.replace("-", " ").title()

            result = MovieContentResponse(
                platform=self.platform_name,
                title=final_title,
                slug=series_slug,
                description=description or "",
                poster=poster,
                total_episodes=len(episodes),
                source_url=clean_url,
                episodes=episodes
            )
            cache.set(cache_key, result)
            return result

    # ==================== CATALOG LISTING EXTRACTION ====================

    async def get_catalog_movies(self) -> List[MovieListItem]:
        """Scrape drama movie listings from ShortFlix homepage."""
        cache_key = "catalog:shortflix:movies"
        cached = cache.get(cache_key)
        if cached:
            return cached

        logger.info("Scraping ShortFlix catalog movies...")
        movies: List[MovieListItem] = []
        seen = set()

        # Check English and Indonesian pages
        urls = ["https://www.shortflix.net/en/home", "https://www.shortflix.net/id/home"]
        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            for home_url in urls:
                try:
                    resp = await client.get(home_url)
                    if resp.status_code != 200:
                        continue
                    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', resp.text)
                    full_text = "".join(chunks).replace(r'\"', '"').replace(r'\\', '\\')

                    pattern = r'\{[^{}]*?"id":\s*"?(\d+)"?[^{}]*?"title":\s*"([^"]+)"[^{}]*?"slug":\s*"([^"]+)"[^{}]*?"thumbnailUrl":\s*"([^"]+)"[^{}]*?\}'
                    for idx, m in enumerate(re.finditer(pattern, full_text)):
                        vid = m.group(1)
                        if vid in seen:
                            continue
                        seen.add(vid)
                        title = m.group(2)
                        slug = m.group(3)
                        thumb = m.group(4)

                        genres = self._infer_genres(title)
                        movies.append(MovieListItem(
                            id=vid,
                            title=title,
                            slug=slug,
                            platform=self.platform_name,
                            thumbnail=thumb,
                            episodes_count=0,
                            description=f"Watch {title} online in HD on ShortFlix.",
                            genres=genres,
                            url=f"https://www.shortflix.net/en/videos/{slug}",
                            views=f"{10 + (idx * 7)}K",
                            likes=f"{5 + (idx * 3)}K",
                            is_trending=idx < 5
                        ))
                except Exception as e:
                    logger.warning(f"Error scraping ShortFlix home {home_url}: {e}")

        # Also add known popular titles if not present
        if "what-the-demon-lord-is-a-cat" not in seen:
            movies.insert(0, MovieListItem(
                id="57422",
                title="What? The Demon Lord Is a CAT?",
                slug="what-the-demon-lord-is-a-cat",
                platform=self.platform_name,
                thumbnail="https://cdn1.nsstorage.space/what-the-demon-lord-is-a-cat/en_US/a07426ca32bd65ac/cover.webp",
                episodes_count=68,
                description="A mighty demon lord falls, reborn as a soft kitten...",
                genres=["Fantasy & Demon", "Comedy", "Rebirth"],
                url="https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat",
                views="120K",
                likes="45K",
                is_trending=True
            ))

        cache.set(cache_key, movies, ttl=600)
        return movies
