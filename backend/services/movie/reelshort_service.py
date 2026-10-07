import re
import json
import asyncio
import httpx
from typing import Dict, Any, List, Optional, Set
from loguru import logger
from services.movie.movie_base import MovieContentResponse, EpisodeItem

class ReelShortMovieService:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,id;q=0.8"
        }

    @staticmethod
    def _page_streams(html: str) -> Dict[str, str]:
        """Bind public video URLs to chapter IDs, never to their position on a page."""
        streams = {}
        def add(chapter_id, stream_url):
            if chapter_id and isinstance(stream_url, str) and re.match(r"^https?://", stream_url):
                streams[str(chapter_id)] = stream_url

        next_data = re.search(r'<script[^>]+id=["\x27]__NEXT_DATA__["\x27][^>]*>(.*?)</script>', html, re.S)
        if next_data:
            try:
                data = json.loads(next_data.group(1)).get("props", {}).get("pageProps", {}).get("data", {})
                add(data.get("chapter_id"), data.get("video_url"))
            except (ValueError, AttributeError):
                pass

        def visit(value):
            if isinstance(value, dict):
                if value.get("@type") == "VideoObject":
                    match = re.search(r"/embed/[^/?]+-([A-Za-z0-9]+)(?:[/?]|$)", value.get("embedUrl", ""))
                    if match:
                        add(match.group(1), value.get("contentUrl"))
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)

        for script in re.finditer(r'<script[^>]+type=["\x27]application/ld\+json["\x27][^>]*>(.*?)</script>', html, re.S):
            try:
                visit(json.loads(script.group(1)))
            except ValueError:
                pass
        return streams

    async def get_movie_content(self, url: str, episode: Optional[int] = None) -> MovieContentResponse:
        clean_url = url.strip()
        logger.info(f"Scraping ReelShort movie from URL: {clean_url}")

        # Extract language prefix
        lang_match = re.search(r'reelshort\.com/([a-z]{2}(?:-[A-Za-z]+)?)/', clean_url)
        prefix = lang_match.group(1) if lang_match else "en"

        series_slug = None
        target_series_url = clean_url
        page_streams: Dict[str, str] = {}
        selected_chapter = None

        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            # Case 1: URL is an episode URL e.g. /episodes/episode-1-the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7-vh535sk0vc
            if "/episodes/" in clean_url:
                resp = await client.get(clean_url)
                if resp.status_code == 200:
                    html = resp.text
                    page_streams.update(self._page_streams(html))

                    # Try reading __NEXT_DATA__
                    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
                    if m:
                        try:
                            d = json.loads(m.group(1))
                            data_block = d.get("props", {}).get("pageProps", {}).get("data", {})
                            book_id = data_block.get("book_id")
                            title_slug = data_block.get("book_title", "").lower()
                            title_slug = re.sub(r'[^a-z0-9]+', '-', title_slug).strip('-')
                            if book_id and title_slug:
                                series_slug = f"{title_slug}-{book_id}"
                                target_series_url = f"https://www.reelshort.com/{prefix}/full-episodes/{series_slug}/1"
                        except Exception as e:
                            logger.warning(f"Failed parsing episode NEXT_DATA: {e}")

            # Case 2: URL is full-episodes URL or resolved
            if "/full-episodes/" in clean_url:
                slug_m = re.search(r'full-episodes/([^/?#]+)', clean_url)
                if slug_m:
                    series_slug = slug_m.group(1)
                target_series_url = clean_url

            resp = await client.get(target_series_url)
            resp.raise_for_status()
            html = resp.text
            # Series pages expose the first stream in VideoObject metadata,
            # while chapter_list contains play_info instead of video_url.
            page_streams.update(self._page_streams(html))

            title = "Unknown ReelShort Drama"
            description = ""
            poster = None
            total_episodes = 0
            episodes: List[EpisodeItem] = []
            added_nums: Set[int] = set()

            m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
            if m:
                try:
                    d = json.loads(m.group(1))
                    page_props = d.get("props", {}).get("pageProps", {})
                    data_block = page_props.get("data", {})
                    build_id = d.get("buildId")

                    title = data_block.get("book_title") or title
                    description = data_block.get("special_desc") or data_block.get("book_desc") or ""
                    poster = data_block.get("book_pic") or poster
                    total_pages = data_block.get("totalPage", 1)
                    total_episodes = data_block.get("chapter_count", 0)

                    if not series_slug:
                        series_slug = data_block.get("book_slug") or data_block.get("slug")

                    def add_chapters(ch_list):
                        nonlocal selected_chapter
                        for ch in ch_list:
                            num = ch.get("serial_number")
                            if not num or num in added_nums:
                                continue
                            added_nums.add(num)
                            ep_title = f"Episode {num}"
                            thumb = ch.get("video_pic") or poster
                            dur = ch.get("duration")
                            chapter_id = str(ch.get("chapter_id") or "")
                            stream_url = ch.get("video_url") or page_streams.get(chapter_id)
                            if num == episode and chapter_id:
                                selected_chapter = chapter_id

                            episodes.append(EpisodeItem(
                                episode_number=num,
                                title=ep_title,
                                stream_url=stream_url,
                                thumbnail=thumb,
                                duration=dur
                            ))

                    # Process initial page chapters
                    initial_chapters = data_block.get("chapter_list", [])
                    add_chapters(initial_chapters)

                    # Paginate through remaining pages if build_id & series_slug exist
                    if build_id and series_slug and total_pages > 1:
                        # Cap at 10 pages for safety
                        max_pg = min(total_pages, 10)
                        for pg in range(2, max_pg + 1):
                            data_url = f"https://www.reelshort.com/_next/data/{build_id}/{prefix}/full-episodes/{series_slug}/{pg}.json"
                            try:
                                pg_resp = await client.get(data_url)
                                if pg_resp.status_code == 200:
                                    pg_data = pg_resp.json().get("pageProps", {}).get("data", {})
                                    add_chapters(pg_data.get("chapter_list", []))
                            except Exception as e:
                                logger.warning(f"Failed fetching ReelShort page {pg}: {e}")

                except Exception as e:
                    logger.error(f"Error parsing ReelShort JSON data: {e}")

            if episode is not None and selected_chapter and series_slug:
                episode_url = f"https://www.reelshort.com/{prefix}/episodes/episode-{episode}-{series_slug}-{selected_chapter}"
                episode_resp = await client.get(episode_url)
                episode_resp.raise_for_status()
                stream = self._page_streams(episode_resp.text).get(selected_chapter)
                for item in episodes:
                    if item.episode_number == episode:
                        item.stream_url = stream

            # Meta tag fallback for title, poster, description
            if title == "Unknown ReelShort Drama":
                t_match = re.search(r'<title>(.*?)</title>', html)
                if t_match:
                    title = t_match.group(1).replace(" - ReelShort", "").strip()

            if not poster:
                img_m = re.search(r'<meta\s+property=["\x27]og:image["\x27]\s+content=["\x27](.*?)["\x27]', html)
                if img_m:
                    poster = img_m.group(1)

            if not description:
                desc_m = re.search(r'<meta\s+name=["\x27]description["\x27]\s+content=["\x27](.*?)["\x27]', html)
                if desc_m:
                    description = desc_m.group(1)

            # Sort episodes by number
            episodes.sort(key=lambda x: x.episode_number)

            # If episodes is empty but we have an initial episode
            if not episodes:
                episodes.append(EpisodeItem(
                    episode_number=1,
                    title="Episode 1",
                    stream_url=None,
                    thumbnail=poster
                ))

            if not total_episodes:
                total_episodes = len(episodes)

            return MovieContentResponse(
                platform="reelshort",
                title=title,
                slug=series_slug,
                description=description,
                poster=poster,
                total_episodes=total_episodes,
                source_url=clean_url,
                episodes=episodes
            )
