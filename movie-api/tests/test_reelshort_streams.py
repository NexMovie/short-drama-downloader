import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from app.core.cache import cache
from app.services.reelshort import ReelShortService


BOOK_URL = "https://www.reelshort.com/en/full-episodes/example-book-book123"


def page(data, video=None):
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"data": data}}}) + '</script>'
    if video:
        html += '<script type="application/ld+json">' + json.dumps({"@graph": [video]}) + '</script>'
    return html


class ReelShortStreamsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        cache.clear()
        self.service = ReelShortService()
        self.book_data = {
            "book_id": "book123", "book_title": "Example Book", "chapter_count": 2,
            "chapter_list": [{"serial_number": 1, "chapter_id": "chapter1"}, {"serial_number": 2, "chapter_id": "chapter2"}],
        }
        self.video = {"@type": "VideoObject", "embedUrl": "https://www.reelshort.com/embed/book123-chapter1", "contentUrl": "https://cdn.example.com/one.m3u8?token=one"}
        self.episode_data = {"chapter_id": "chapter2", "serial_number": 2, "video_url": "https://cdn.example.com/two.m3u8?token=two", "book_id": "book123", "book_title": "Example Book"}
        self.client = AsyncMock()
        self.client.__aenter__.return_value = self.client

        async def get(url):
            html = page(self.episode_data) if "/episodes/" in url else page(self.book_data, self.video)
            return httpx.Response(200, text=html, request=httpx.Request("GET", url))
        self.client.get.side_effect = get
        self.mock_client = patch("app.services.reelshort.httpx.AsyncClient", return_value=self.client)
        self.mock_client.start()
        self.addCleanup(self.mock_client.stop)
        self.addCleanup(cache.clear)

    async def test_series_video_metadata_resolves_first_episode_and_preserves_query(self):
        result = await self.service.get_movie_content(BOOK_URL)
        self.assertEqual(result.episodes[0].stream_url, self.video["contentUrl"])
        self.assertIsNone(result.episodes[1].stream_url)

    async def test_selected_episode_fetches_fresh_url_despite_cached_catalog(self):
        await self.service.get_movie_content(BOOK_URL)
        result = await self.service.get_movie_content(BOOK_URL, episode=2)
        self.assertEqual(result.episodes[1].stream_url, self.episode_data["video_url"])
        self.assertTrue(any("episode-2-example-book-book123-chapter2" in call.args[0] for call in self.client.get.call_args_list))

    async def test_episode_two_input_does_not_replace_episode_one_with_the_wrong_video(self):
        result = await self.service.get_movie_content("https://www.reelshort.com/episodes/episode-2-example-book-book123-chapter2")
        self.assertEqual(result.episodes[0].stream_url, self.video["contentUrl"])
        self.assertEqual(result.episodes[1].stream_url, self.episode_data["video_url"])

    async def test_selected_episode_without_public_stream_stays_unavailable(self):
        self.episode_data["video_url"] = None
        result = await self.service.get_movie_content(BOOK_URL, episode=2)
        self.assertIsNone(result.episodes[1].stream_url)
        self.assertEqual(result.episodes[0].stream_url, self.video["contentUrl"])

    def test_ignores_image_urls_and_non_http_media_urls(self):
        self.video["contentUrl"] = "file:///tmp/movie.mp4"
        self.assertEqual(self.service._page_streams(page({}, self.video)), {})
        self.video["@type"] = "ImageObject"
        self.video["contentUrl"] = "https://cdn.example.com/cover.jpg"
        self.assertEqual(self.service._page_streams(page({}, self.video)), {})


if __name__ == "__main__":
    unittest.main()
