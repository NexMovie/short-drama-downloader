import httpx
import re
import json
from typing import List, Dict, Any
from loguru import logger
from bs4 import BeautifulSoup
from services.video.base_video_service import BaseVideoService

class ReelShortBrowseService(BaseVideoService):
    cache_key_version = "canonical-v2"

    def __init__(self):
        super().__init__(service_name="ReelShort")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
        }

    def _find_key_recursive(self, data: Any, target_key: str) -> Any:
        """Helper to find a key in a deeply nested dictionary/list"""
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

    async def scrape_browse_list(self, language: str) -> Dict[str, Any]:
        """Robust implementation that recursively searches the data JSON for shelves and banners"""
        
        lang_map = {
            "English": "", "Indonesian": "/id", "Spanish": "/es", "Portuguese": "/pt",
            "German": "/de", "French": "/fr", "Filipino": "/en", "Thai": "/th",
            "Vietnamese": "/vi", "Korean": "/ko", "Japanese": "/ja", "Malay": "/id", "Chinese": "/zh-TW"
        }
        
        base_path = lang_map.get(language, "")
        url = f"https://www.reelshort.com{base_path}"
        
        logger.info(f"🌐 Scraping ReelShort robustly: {url} (Lang: {language})")
        
        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                html = response.text
                
                json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
                if not json_match:
                    json_match = re.search(r'{"props":{.*?}}', html)
                
                if not json_match:
                    logger.error("Could not find data JSON")
                    return {"shelves": [], "banners": []}

                data = json.loads(json_match.group(1))
                
                # Robustly find shelf list and banners
                shelf_list = self._find_key_recursive(data, "bookShelfList") or []
                banners_raw = self._find_key_recursive(data, "banners") or []

                logger.info(f"🔍 Found {len(shelf_list)} raw shelves and {len(banners_raw)} raw banners")

                # Process Banners
                banners = []
                for b in banners_raw:
                    param = b.get("jump_param", {})
                    book_id = param.get("book_id")
                    title = b.get("title", "Popular Drama")
                    pic = b.get("pic") or b.get("image")
                    if not pic or not book_id: continue
                    
                    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                    # Extract banner stats and description for cinematic effect
                    # Banners may have stats directly or in param
                    desc = b.get("book_desc") or b.get("intro") or param.get("special_desc") or ""
                    play_count = b.get("play_count") or param.get("play_count") or 0
                    favor_count = b.get("favor_count") or param.get("favor_count") or 0
                    
                    banners.append({
                        "id": book_id,
                        "title": title,
                        "image": pic,
                        "description": desc,
                        "views": str(play_count),
                        "likes": str(favor_count),
                        "url": f"https://www.reelshort.com/en/full-episodes/{slug}-{book_id}"
                    })





                # Process Shelves with flexible title mapping
                title_map = {
                    "New Release": "New Release 🚀",
                    "Hit series": "Hit Series 🔥",
                    "Love at First Sight": "Love at First Sight 💘",
                    "Hidden Identity": "Hidden Identity 🎭",
                    "Asian Stories": "Asian Stories 🌏",
                    "Sweet Revenge": "Sweet Revenge 💅",
                    "All For Love": "All For Love ❤️",
                    "Alpha": "Alpha's World 🐺"
                }

                shelves = []
                for shelf in shelf_list:
                    raw_name = shelf.get("bookshelf_name", "")
                    if not raw_name or "Continue Watching" in raw_name:
                        continue
                        
                    # Find matching title in map
                    name = raw_name
                    for key, emoji_title in title_map.items():
                        if key.lower() in raw_name.lower():
                            name = emoji_title
                            break
                    
                    # If no match and no emoji in name, add a default spark
                    if name == raw_name and not any(ord(c) > 127 for c in raw_name):
                        name = f"{raw_name} ✨"

                    books = shelf.get("books", [])
                    if not books:
                        continue
                        
                    items = []
                    for book in books:
                        if not isinstance(book, dict): continue
                        book_id = book.get("t_book_id") or book.get("book_id") or book.get("id")
                        title = book.get("book_title") or book.get("title") or book.get("name", "Unknown Drama")
                        pic = book.get("book_pic") or book.get("book_pic_m") or book.get("book_image") or book.get("pic") or book.get("image")
                        if not book_id or not pic: continue
                        
                        slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                        
                        # Preserve the catalog ID, but use the provider book_id in detail URLs.
                        items.append({
                            "id": book_id,
                            "title": title,
                            "thumbnail": pic,
                            "episodes": book.get("chapter_count", book.get("chapters", 0)),
                            "description": book.get("book_desc") or book.get("intro") or book.get("description") or book.get("special_desc") or "",
                            "views": str(play_count),
                            "likes": str(favor_count),
                            "url": f"https://www.reelshort.com/en/full-episodes/{slug}-{book.get('book_id') or book_id}"
                        })




                    
                    if items:
                        # Find the best ID for the shelf more_url
                        raw_id = shelf.get("bookshelf_id") or shelf.get("id") or shelf.get("bookshelfId") or shelf.get("jump_id") 
                        jump_url = shelf.get("jump_url") or ""
                        
                        # Try to extract ID from jump_url if missing (e.g. shelf/name-12345)
                        if not raw_id and "-" in jump_url:
                            url_match = re.search(r'-(\d+)$', jump_url.rstrip('/'))
                            if url_match:
                                raw_id = url_match.group(1)

                        slug = re.sub(r'[^a-z0-9]+', '-', raw_name.lower()).strip('-')
                        
                        # Fallback for known IDs if scraping fails
                        if not raw_id:
                            name_low = raw_name.lower()
                            if "release" in name_low: raw_id = "119161"
                            elif "hidden" in name_low: raw_id = "119162"
                            elif "forbidden" in name_low: raw_id = "119163"
                            elif "love" in name_low: raw_id = "119164"
                        
                        more_url = f"https://www.reelshort.com/shelf/{slug}-{raw_id}" if raw_id else None
                        
                        # Last ditch effort: use the literal jump_url if it looks correct
                        if not more_url and jump_url.startswith('/shelf/'):
                             more_url = f"https://www.reelshort.com{jump_url}"
                        
                        shelves.append({
                            "id": raw_id,
                            "name": name,
                            "items": items,
                            "more_url": more_url
                        })

                return {
                    "banners": banners[:5],
                    "shelves": shelves
                }

        except Exception as e:
            logger.error(f"❌ ReelShort robust scraping failed: {e}")
            return {"shelves": [], "banners": []}

    async def get_shelf_list_cached(self, url: str, page: int = 1) -> Dict[str, Any]:
        """Cache-aside pattern for shelf content"""
        # Create a unique cache key based on the shelf URL and page
        shelf_slug = url.split('/')[-1] if '/' in url else "default"
        cache_key = f"video:shelf:reelshort:canonical-v2:{shelf_slug}:p{page}"
        
        # Respect 'disable cache' setting
        if self.is_cache_enabled():
            cached_data = self.get_from_cache(cache_key)
            if cached_data:
                return cached_data
            
        data = await self.scrape_shelf_list(url, page)
        if data.get("items") and self.is_cache_enabled():
            self.save_to_cache(cache_key, data, ttl=3600*3) # Cache for 3 hours
        return data

    async def scrape_shelf_list(self, url: str, page: int = 1) -> Dict[str, Any]:
        """Scrape a dedicated shelf page for a full movie list with pagination support"""
        
        # Correct URL pattern for pagination as requested: shelf/[slug]-[id]/[page]
        target_url = url if page <= 1 else f"{url.rstrip('/')}/{page}"
        logger.info(f"📚 Scraping ReelShort Shelf (Page {page}): {target_url}")
        
        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                response = await client.get(target_url)
                response.raise_for_status()
                html = response.text
                
                json_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html)
                if not json_match:
                    logger.error("Could not find data JSON on shelf page")
                    return {"name": "Shelf Collection", "items": []}

                data = json.loads(json_match.group(1))
                
                # Extract results count if present
                total_results = self._find_key_recursive(data, "total") or self._find_key_recursive(data, "count") or 0
                logger.info(f"Targeting shelf with ~{total_results} results")

                items = []
                # Very aggressive recursive search for ANY list of books/dramas
                found_books = self._find_key_recursive(data, "book_list") or self._find_key_recursive(data, "books") or self._find_key_recursive(data, "list") or self._find_key_recursive(data, "productList") or []
                
                # If no direct hit, find ANY list that contains objects with 'book_title' or 'title'
                if not found_books or not isinstance(found_books, list):
                    def find_any_book_list(obj):
                        if isinstance(obj, list):
                            if len(obj) > 0 and isinstance(obj[0], dict) and (obj[0].get('book_title') or obj[0].get('title')):
                                return obj
                            for item in obj:
                                res = find_any_book_list(item)
                                if res: return res
                        if isinstance(obj, dict):
                            for v in obj.values():
                                res = find_any_book_list(v)
                                if res: return res
                        return None
                    found_books = find_any_book_list(data) or []

                for book in found_books:
                    if not isinstance(book, dict): continue
                    book_id = book.get("t_book_id") or book.get("book_id") or book.get("id")
                    title = book.get("book_title") or book.get("title") or book.get("name", "Unknown Drama")
                    pic = book.get("book_pic") or book.get("book_pic_m") or book.get("book_image") or book.get("pic") or book.get("image")
                    if not book_id or not pic: continue
                    
                    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
                    
                    # Handle overly long internal IDs (e.g. 202600000000003873 -> 3873)
                    final_id = str(book_id)
                    if len(final_id) > 12 and final_id.startswith("202"):
                        match = re.search(r'0+([1-9]\d*)$', final_id)
                        if match:
                            final_id = match.group(1)
                        else:
                            final_id = final_id[-6:]

                    items.append({
                        "id": book_id,
                        "title": title,
                        "thumbnail": pic,
                        "episodes": book.get("chapter_count", book.get("chapters", 0)),
                        "description": book.get("book_desc") or book.get("intro") or book.get("description") or book.get("special_desc") or "",
                        "views": str(book.get("play_count") or 0),
                        "likes": str(book.get("favor_count") or 0),
                        "url": f"https://www.reelshort.com/en/full-episodes/{slug}-{book.get('book_id') or book_id}"
                    })




                
                logger.info(f"✅ Successfully extracted {len(items)} items from shelf page")
                
                shelf_name = "Collection 🎬"
                if page == 1:
                    shelf_name = self._find_key_recursive(data, "bookshelf_name") or "Collection"
                
                # Handle actual results slicing for pagination
                # If the returned list is larger than the requested page's slice, we slice it locally
                page_size = 20
                start_idx = (page - 1) * page_size
                end_idx = start_idx + page_size
                
                # If we have more than page_size items, we slice them
                # Note: ReelShort often returns many items in the initial JSON
                paged_items = items[start_idx:end_idx] if len(items) > start_idx else []
                
                return {
                    "name": shelf_name,
                    "items": paged_items if items else [],
                    "total": total_results or len(items)
                }

        except Exception as e:
            logger.error(f"❌ ReelShort shelf scraping failed: {e}")
            return {"name": "Collection", "items": []}
