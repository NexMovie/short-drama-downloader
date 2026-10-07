import re
import json
import httpx
from typing import Dict, Any, List, Optional, Set
from loguru import logger
from app.services.base import BaseMovieService
from app.schemas.movie import MovieContentResponse, EpisodeItem, MovieListItem
from app.schemas.browse import BrowseResponse, BannerItem, ShelfItem, BrowseItem, ShelfDetailResponse
from app.core.cache import cache

class ReelShortService(BaseMovieService):
    def __init__(self):
        super().__init__(platform_name="reelshort")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,id;q=0.8"
        }

    def _find_key_recursive(self, data: Any, target_key: str) -> Any:
        """Helper to find a key in deeply nested dictionaries/lists."""
        if isinstance(data, dict):
            if target_key in data:
                return data[target_key]
            for val in data.values():
                result = self._find_key_recursive(val, target_key)
                if result is not None:
                    return result
        elif isinstance(data, list):
            for item in data:
                result = self._find_key_recursive(item, target_key)
                if result is not None:
                    return result
        return None

    # ==================== MOVIE CONTENT EXTRACTION ====================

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
        cache_key = f"movie:content:reelshort:{clean_url}"
        cached = cache.get(cache_key)
        if cached and episode is None:
            logger.info(f"Returning cached ReelShort content for: {clean_url}")
            return cached

        logger.info(f"Scraping ReelShort drama from URL: {clean_url}")

        # Extract language prefix
        lang_match = re.search(r'reelshort\.com/([a-z]{2}(?:-[A-Za-z]+)?)/', clean_url)
        prefix = lang_match.group(1) if lang_match else "en"

        series_slug = None
        target_series_url = clean_url
        page_streams: Dict[str, str] = {}
        selected_chapter = None

        async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
            # Case 1: URL is single episode view e.g. /episodes/episode-1-...
            if "/episodes/" in clean_url:
                resp = await client.get(clean_url)
                if resp.status_code == 200:
                    html = resp.text
                    page_streams.update(self._page_streams(html))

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
                            logger.warning(f"Error parsing episode NEXT_DATA: {e}")

            # Case 2: URL is full-episodes view or resolved
            if "/full-episodes/" in clean_url:
                slug_m = re.search(r'full-episodes/([^/?#]+)', clean_url)
                if slug_m:
                    series_slug = slug_m.group(1)
                target_series_url = clean_url

            resp = await client.get(target_series_url)
            resp.raise_for_status()
            html = resp.text
            # New series pages expose the first stream in VideoObject metadata,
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

                    # Paginate remaining pages if available
                    if build_id and series_slug and total_pages > 1:
                        max_pg = min(total_pages, 10)
                        for pg in range(2, max_pg + 1):
                            data_url = f"https://www.reelshort.com/_next/data/{build_id}/{prefix}/full-episodes/{series_slug}/{pg}.json"
                            try:
                                pg_resp = await client.get(data_url)
                                if pg_resp.status_code == 200:
                                    pg_data = pg_resp.json().get("pageProps", {}).get("data", {})
                                    add_chapters(pg_data.get("chapter_list", []))
                            except Exception as e:
                                logger.warning(f"Error fetching ReelShort page {pg}: {e}")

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

            # Meta tag fallback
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

            episodes.sort(key=lambda x: x.episode_number)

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
                slug=series_slug,
                description=description,
                poster=poster,
                total_episodes=total_episodes,
                source_url=clean_url,
                episodes=episodes
            )
            cache.set(cache_key, result)
            return result

    # ==================== CATALOG LISTING & GENRES ====================

    async def get_catalog_movies(self, language: str = "English") -> List[MovieListItem]:
        """Extract all drama movie listings across shelves with their genres and stats."""
        cache_key = f"catalog:reelshort:canonical-v2:movies:{language.lower()}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        lang_map = {
            "English": "", "Indonesian": "/id", "Spanish": "/es", "Portuguese": "/pt",
            "German": "/de", "French": "/fr", "Filipino": "/en", "Thai": "/th",
            "Vietnamese": "/vi", "Korean": "/ko", "Japanese": "/ja", "Malay": "/id", "Chinese": "/zh-TW"
        }
        base_path = lang_map.get(language, "")
        url = f"https://www.reelshort.com{base_path}"

        logger.info(f"Extracting ReelShort catalog movies from: {url}")
        movies: List[MovieListItem] = []
        seen = set()

        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                response = await client.get(url)
                if response.status_code != 200:
                    return []
                html = response.text

                json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
                if not json_match:
                    return []

                data = json.loads(json_match.group(1))
                shelf_list = self._find_key_recursive(data, "bookShelfList") or []

                for shelf in shelf_list:
                    shelf_name = shelf.get("bookshelf_name") or ""
                    is_top_shelf = "top" in shelf_name.lower() or "new release" in shelf_name.lower()
                    
                    for b in shelf.get("books", []):
                        if not isinstance(b, dict):
                            continue
                        bid = str(b.get("book_id") or b.get("t_book_id") or b.get("id"))
                        if not bid or bid in seen:
                            continue
                        seen.add(bid)

                        title = b.get("book_title") or b.get("title") or "Unknown Drama"
                        pic = b.get("book_pic") or b.get("book_image") or b.get("pic")
                        slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')

                        # Extract clean genres
                        genres: Set[str] = set()
                        # Clean shelf name if it is a thematic category
                        if shelf_name and not any(k in shelf_name.lower() for k in ["top", "new release", "more recommended"]):
                            clean_s = re.sub(r'[^\w\s&]', '', shelf_name).strip()
                            if clean_s:
                                genres.add(clean_s)

                        # Themes from book object
                        for th in b.get("theme_list", []):
                            if isinstance(th, dict):
                                tag_name = th.get("tag_name")
                                if tag_name and tag_name not in ["All", "All Ages", "Female", "Male"]:
                                    genres.add(tag_name)
                            elif isinstance(th, str) and not th.startswith("{") and th not in ["All", "Female", "Male"]:
                                genres.add(th)

                        if not genres:
                            genres.add("Drama")

                        reads = b.get("read_count") or b.get("play_count") or 0
                        collects = b.get("collect_count") or b.get("favor_count") or 0

                        movies.append(MovieListItem(
                            id=bid,
                            title=title,
                            slug=slug,
                            platform=self.platform_name,
                            thumbnail=pic,
                            episodes_count=b.get("chapter_count", 0),
                            description=b.get("special_desc") or b.get("book_desc") or "",
                            genres=sorted(list(genres)),
                            url=f"https://www.reelshort.com/en/full-episodes/{slug}-{bid}",
                            views=f"{reads // 1000}K" if reads >= 1000 else str(reads),
                            likes=f"{collects // 1000}K" if collects >= 1000 else str(collects),
                            is_trending=is_top_shelf
                        ))

            cache.set(cache_key, movies, ttl=600)
            return movies

        except Exception as e:
            logger.error(f"ReelShort catalog movies extraction failed: {e}")
            return []

    # ==================== BROWSE SHELVES & BANNERS ====================

    async def get_browse_list(self, language: str = "English") -> BrowseResponse:
        cache_key = f"browse:reelshort:canonical-v2:{language.lower()}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        lang_map = {
            "English": "", "Indonesian": "/id", "Spanish": "/es", "Portuguese": "/pt",
            "German": "/de", "French": "/fr", "Filipino": "/en", "Thai": "/th",
            "Vietnamese": "/vi", "Korean": "/ko", "Japanese": "/ja", "Malay": "/id", "Chinese": "/zh-TW"
        }
        base_path = lang_map.get(language, "")
        url = f"https://www.reelshort.com{base_path}"

        logger.info(f"Scraping ReelShort catalog: {url} (Lang: {language})")

        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                html = response.text

                json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
                if not json_match:
                    return BrowseResponse(banners=[], shelves=[])

                data = json.loads(json_match.group(1))
                shelf_list = self._find_key_recursive(data, "bookShelfList") or []
                banners_raw = self._find_key_recursive(data, "banners") or []

                banners = []
                for b in banners_raw:
                    param = b.get("jump_param", {})
                    book_id = param.get("book_id")
                    title = b.get("title", "Popular Drama")
                    pic = b.get("pic") or b.get("image")
                    if not pic or not book_id:
                        continue
                    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                    desc = b.get("book_desc") or b.get("intro") or param.get("special_desc") or ""
                    banners.append(BannerItem(
                        id=str(book_id),
                        title=title,
                        image=pic,
                        description=desc,
                        views=str(b.get("play_count") or 0),
                        likes=str(b.get("favor_count") or 0),
                        url=f"https://www.reelshort.com/en/full-episodes/{slug}-{book_id}"
                    ))

                shelves = []
                for shelf in shelf_list:
                    raw_name = shelf.get("bookshelf_name", "")
                    if not raw_name or "Continue Watching" in raw_name:
                        continue

                    books = shelf.get("books", [])
                    items = []
                    for book in books:
                        if not isinstance(book, dict):
                            continue
                        book_id = book.get("t_book_id") or book.get("book_id") or book.get("id")
                        title = book.get("book_title") or book.get("title") or "Unknown Drama"
                        pic = book.get("book_pic") or book.get("book_image") or book.get("pic")
                        if not book_id or not pic:
                            continue
                        slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                        items.append(BrowseItem(
                            id=str(book_id),
                            title=title,
                            thumbnail=pic,
                            episodes=book.get("chapter_count", 0),
                            description=book.get("book_desc") or book.get("intro") or "",
                            url=f"https://www.reelshort.com/en/full-episodes/{slug}-{book.get('book_id') or book_id}"
                        ))

                    if items:
                        raw_id = shelf.get("bookshelf_id") or shelf.get("id")
                        slug = re.sub(r'[^a-z0-9]+', '-', raw_name.lower()).strip('-')
                        more_url = f"https://www.reelshort.com/shelf/{slug}-{raw_id}" if raw_id else None
                        shelves.append(ShelfItem(
                            id=str(raw_id) if raw_id else None,
                            name=raw_name,
                            items=items,
                            more_url=more_url
                        ))

                result = BrowseResponse(banners=banners[:5], shelves=shelves)
                cache.set(cache_key, result, ttl=600)
                return result

        except Exception as e:
            logger.error(f"ReelShort catalog scraping failed: {e}")
            return BrowseResponse(banners=[], shelves=[])

    async def get_shelf_list(self, url: str, page: int = 1) -> ShelfDetailResponse:
        cache_key = f"shelf:reelshort:canonical-v2:{url}:p{page}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        target_url = url if page <= 1 else f"{url.rstrip('/')}/{page}"
        logger.info(f"Scraping ReelShort shelf page {page}: {target_url}")

        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                response = await client.get(target_url)
                response.raise_for_status()
                html = response.text

                json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
                if not json_match:
                    return ShelfDetailResponse(name="Collection", items=[], total=0)

                data = json.loads(json_match.group(1))
                shelf_name = self._find_key_recursive(data, "bookshelf_name") or "Collection"
                found_books = (
                    self._find_key_recursive(data, "book_list") or
                    self._find_key_recursive(data, "books") or
                    self._find_key_recursive(data, "productList") or []
                )

                items = []
                for book in found_books:
                    if not isinstance(book, dict):
                        continue
                    book_id = book.get("t_book_id") or book.get("book_id") or book.get("id")
                    title = book.get("book_title") or book.get("title") or "Unknown Drama"
                    pic = book.get("book_pic") or book.get("book_image") or book.get("pic")
                    if not book_id or not pic:
                        continue
                    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                    items.append(BrowseItem(
                        id=str(book_id),
                        title=title,
                        thumbnail=pic,
                        episodes=book.get("chapter_count", 0),
                        description=book.get("book_desc") or "",
                        url=f"https://www.reelshort.com/en/full-episodes/{slug}-{book.get('book_id') or book_id}"
                    ))

                page_size = 20
                start_idx = (page - 1) * page_size
                paged_items = items[start_idx:start_idx + page_size] if len(items) > start_idx else []

                result = ShelfDetailResponse(
                    name=shelf_name,
                    items=paged_items if items else [],
                    total=len(items)
                )
                cache.set(cache_key, result, ttl=600)
                return result

        except Exception as e:
            logger.error(f"ReelShort shelf scraping failed: {e}")
            return ShelfDetailResponse(name="Collection", items=[], total=0)
