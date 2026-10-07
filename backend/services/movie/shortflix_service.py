import re
import json
import httpx
from typing import Dict, Any, List, Optional
from loguru import logger
from services.movie.movie_base import MovieContentResponse, EpisodeItem

class ShortFlixService:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,id;q=0.8"
        }

    async def get_movie_content(self, url: str) -> MovieContentResponse:
        """
        Extract full movie/drama content from ShortFlix given any drama URL.
        Supports base drama URL or episode-specific URL.
        """
        clean_url = url.strip()
        # Extract series slug
        slug_match = re.search(r"/videos/([^/?#]+)", clean_url)
        series_slug = slug_match.group(1) if slug_match else "shortflix_series"
        
        # Base series URL (without episode suffix)
        base_drama_url = re.sub(r"/episode-\d+.*", "", clean_url)
        
        logger.info(f"Scraping ShortFlix movie: {series_slug} from {base_drama_url}")

        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            resp = await client.get(base_drama_url)
            html = resp.text
            
            # 1. Metadata extraction
            title = None
            description = None
            poster = None

            # Check Schema.org JSON-LD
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

            # 2. Extract m3u8 links from base page
            all_links = re.findall(r'https?[:\\u002f]+[^\s"\'\\<>]*\.m3u8[^\s"\'\\<>]*', html)
            clean_links = [l.replace(r"\u002f", "/").replace(r"\/", "/").replace("\\", "") for l in all_links]

            ep_map: Dict[int, str] = {}
            for link in clean_links:
                match = re.search(r"/[0-9a-f]{16}/(\d{1,3})/", link) or re.search(r"/(\d{1,3})/(?:[a-zA-Z_]+)/[0-9]+p/", link)
                if match:
                    ep_num = int(match.group(1))
                    if ep_num not in ep_map:
                        ep_map[ep_num] = link

            # 3. If needed, fetch episode 1 page for more streams or episode metadata
            ep1_url = f"{base_drama_url.rstrip('/')}/episode-1"
            episode_meta_dict: Dict[int, Dict[str, Any]] = {}

            # Always check episode 1 page to get episode titles, durations, and thumbnails
            try:
                ep1_resp = await client.get(ep1_url)
                if ep1_resp.status_code == 200:
                    ep1_html = ep1_resp.text
                    
                    # Additional m3u8 streams on episode 1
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
                    
                    # Pattern for episode objects: {"id":"...","videoId":"...","title":"Episode X",...,"episodeNumber":X,...}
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
                logger.warning(f"ShortFlix episode 1 lookup notice: {e}")

            # 4. Build episode list
            ep_numbers = set(ep_map.keys()) | set(episode_meta_dict.keys())
            # If no episode objects or links found, fallback to at least episode 1
            if not ep_numbers:
                ep_numbers = {1}

            episodes: List[EpisodeItem] = []
            for ep_num in sorted(ep_numbers):
                meta = episode_meta_dict.get(ep_num, {})
                ep_title = meta.get("title") or f"Episode {ep_num}"
                ep_thumb = meta.get("thumbnailUrl") or poster
                duration = meta.get("duration")
                stream_url = ep_map.get(ep_num)

                # Detect quality from stream_url if present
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

            # Final title fallback
            final_title = title or series_slug.replace("-", " ").title()

            return MovieContentResponse(
                platform="shortflix",
                title=final_title,
                slug=series_slug,
                description=description or "",
                poster=poster,
                total_episodes=len(episodes),
                source_url=clean_url,
                episodes=episodes
            )
