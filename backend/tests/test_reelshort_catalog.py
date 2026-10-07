import copy
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from services.video.reelshort_browse_service import ReelShortBrowseService
from services.movie.reelshort_service import ReelShortMovieService
from app.core.cache import cache
from app.services.reelshort import ReelShortService


CATALOG_ID = "204200150000007655"
BOOK_ID = "6ab397e13282a14d03058cf7"
MOVIE_URL = f"https://www.reelshort.com/en/full-episodes/the-alpha-s-forbidden-bunny-{BOOK_ID}"
BOOK = {
    "t_book_id": CATALOG_ID, "book_id": BOOK_ID,
    "book_title": "The Alpha's Forbidden Bunny",
    "book_pic": "https://cdn.example.com/poster.jpg", "chapter_count": 38,
}


def page(data):
    return '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"data": data}}}) + '</script>'


class ReelShortCatalogTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        # Browse parsing does not require a database or provider credentials.
        with patch("services.video.base_video_service.SessionLocal"):
            self.backend = ReelShortBrowseService()
        self.modern = ReelShortService()
        self.data = {
            "banners": [{"jump_param": {"book_id": BOOK_ID}, "title": BOOK["book_title"], "pic": BOOK["book_pic"]}],
            "bookShelfList": [{"bookshelf_name": "New Release", "bookshelf_id": "119161", "books": [copy.deepcopy(BOOK)]}],
        }
        self.client = AsyncMock()
        self.client.__aenter__.return_value = self.client

        async def get(url):
            return httpx.Response(200, text=page(self.data), request=httpx.Request("GET", url))

        self.client.get.side_effect = get
        client_patch = patch("httpx.AsyncClient", return_value=self.client)
        client_patch.start()
        self.addCleanup(client_patch.stop)

    async def test_backend_browse_preserves_card_id_and_uses_canonical_url(self):
        result = await self.backend.scrape_browse_list("English")
        item = result["shelves"][0]["items"][0]
        self.assertEqual(item["id"], CATALOG_ID)
        self.assertEqual(item["url"], MOVIE_URL)
        self.assertEqual(result["banners"][0]["url"], MOVIE_URL)

    async def test_modern_browse_preserves_card_id_and_uses_canonical_url(self):
        result = await self.modern.get_browse_list()
        self.assertEqual(result.shelves[0].items[0].id, CATALOG_ID)
        self.assertEqual(result.shelves[0].items[0].url, MOVIE_URL)
        self.assertEqual(result.banners[0].url, MOVIE_URL)

    async def test_both_shelf_parsers_use_canonical_url(self):
        self.data = {"bookshelf_name": "New Release", "books": [BOOK]}
        result = await self.backend.scrape_shelf_list("https://www.reelshort.com/shelf/new-release-119161")
        self.assertEqual(result["items"][0]["id"], CATALOG_ID)
        self.assertEqual(result["items"][0]["url"], MOVIE_URL)
        result = await self.modern.get_shelf_list("https://www.reelshort.com/shelf/new-release-119161")
        self.assertEqual(result.items[0].id, CATALOG_ID)
        self.assertEqual(result.items[0].url, MOVIE_URL)

    async def test_missing_canonical_id_retains_legacy_url(self):
        del self.data["bookShelfList"][0]["books"][0]["book_id"]
        legacy_url = MOVIE_URL.replace(BOOK_ID, CATALOG_ID)
        result = await self.backend.scrape_browse_list("English")
        self.assertEqual(result["shelves"][0]["items"][0]["url"], legacy_url)
        result = await self.modern.get_browse_list()
        self.assertEqual(result.shelves[0].items[0].url, legacy_url)

    async def test_old_backend_cache_cannot_reintroduce_numeric_urls(self):
        old = {"shelves": [{"items": [{"url": MOVIE_URL.replace(BOOK_ID, CATALOG_ID)}]}]}
        with patch("services.video.base_video_service.RedisCache.get", side_effect=lambda key: json.dumps(old) if key == "video:browse:reelshort:english" else None) as read, patch("services.video.base_video_service.RedisCache.set"):
            result = await self.backend.get_browse_list_cached("English")
        self.assertEqual(result["shelves"][0]["items"][0]["url"], MOVIE_URL)
        self.assertIn("canonical-v2", read.call_args.args[0])

    async def test_old_modern_cache_cannot_reintroduce_numeric_urls(self):
        cache.set("browse:reelshort:english", {"shelves": []})
        result = await self.modern.get_browse_list()
        self.assertEqual(result.shelves[0].items[0].url, MOVIE_URL)

    async def test_catalog_to_detail_round_trip_no_longer_requests_the_404_url(self):
        catalog = await self.backend.scrape_browse_list("English")
        self.client.get.reset_mock()
        content = {
            "book_title": BOOK["book_title"], "book_pic": BOOK["book_pic"], "chapter_count": 38,
            "chapter_list": [{"serial_number": 1, "chapter_id": "chapter1", "duration": 90}],
        }

        async def get(url):
            status = 200 if url == MOVIE_URL else 404
            return httpx.Response(status, text=page(content), request=httpx.Request("GET", url))

        self.client.get.side_effect = get
        result = await ReelShortMovieService().get_movie_content(catalog["shelves"][0]["items"][0]["url"])
        self.assertEqual(result.title, BOOK["book_title"])
        self.assertEqual(result.total_episodes, 38)
        self.assertEqual(result.source_url, MOVIE_URL)
        self.assertEqual(result.episodes[0].episode_number, 1)
        self.client.get.assert_awaited_once_with(MOVIE_URL)


if __name__ == "__main__":
    unittest.main()
