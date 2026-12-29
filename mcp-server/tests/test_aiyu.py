import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from mcp.server.mcpserver.exceptions import ToolError

import aiyu
from server import create_server


URL = "https://aiyushort.com/video/37724"
PLAYLIST = f"https://{aiyu.CDN}/media/episode.m3u8"
MANIFEST = b"#EXTM3U\n#EXTINF:5,\na.ts\n#EXTINF:6,\nb.ts\n#EXT-X-ENDLIST\n"


def page(**data):
    data.update(book_id=aiyu.BOOK, book_title=aiyu.EDITION)
    payload = json.dumps({"props": {"pageProps": {"data": data}}})
    return f'<script id="__NEXT_DATA__" type="application/json">{payload}</script>'


def catalog():
    link = f"/zh-TW/episodes/episode-6-title-{aiyu.BOOK}-correct"
    return page(total=77, paid_start=9) + f'<a href="{link}">6</a>'


class EpisodeTest(unittest.IsolatedAsyncioTestCase):
    def test_only_verified_series(self):
        for url in (URL, URL + "/", "https://hongguoduanju.com/player/7537619603967462425",
                    "https://hongguoduanju.com/detail?series_id=7537619603967462425"):
            self.assertEqual(aiyu.resolve_series(url), ("37724", "驯野"))
        for url in (URL + "1", URL + "/other", "https://aiyushort.com.evil.example/video/37724"):
            with self.assertRaises(aiyu.ToolError):
                aiyu.resolve_series(url)

    async def test_mcp_downloads_ts_in_order_and_only_remuxes(self):
        def handle(request):
            path = request.url.path
            if "/movie/" in path:
                return httpx.Response(200, text=catalog())
            if "/episodes/" in path:
                return httpx.Response(200, text=page(serial_number=6, chapter_id="correct",
                                                      duration=11, video_url=PLAYLIST))
            if path.endswith(".m3u8"):
                return httpx.Response(200, content=MANIFEST)
            return httpx.Response(200, content=b"G" + path[-4].encode() * 187)

        def media(tool, *args):
            if tool == "ffprobe":
                return json.dumps({"streams": [
                    {"codec_type": "video", "duration": "11", "width": 720, "height": 1280},
                    {"codec_type": "audio", "duration": "11.03"},
                ]})
            if "-c" in args:
                self.assertEqual(args[args.index("-c") + 1], "copy")
                transport = Path(args[args.index("-i") + 1])
                self.assertEqual(transport.read_bytes(), b"G" + b"a"*187 + b"G" + b"b"*187)
                Path(args[-1]).write_bytes(b"remuxed")
            else:
                self.assertIn("null", args)
            return b""

        server = create_server()
        client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        with TemporaryDirectory() as directory, patch("aiyu.httpx.AsyncClient", return_value=client), \
             patch("aiyu.shutil.which", return_value="bin"), patch("aiyu.run_media", side_effect=media):
            args = {"url": URL, "episode": 6, "output_dir": directory}
            result = (await server.call_tool("download_aiyu_episode", args)).structured_content
            self.assertEqual(result["method"], "direct_hls")
            self.assertIn("reelshort.com", result["source_url"])
            self.assertEqual(Path(result["output_path"]).name, "006.mp4")
            with self.assertRaisesRegex(ToolError, "already exists"):
                await aiyu.download_episode(URL, 6, directory)
            self.assertEqual(Path(directory, "006.mp4").read_bytes(), b"remuxed")

    async def test_paid_episode_stops_at_catalog(self):
        with patch("aiyu.get", return_value=catalog().encode()) as fetch:
            with self.assertRaisesRegex(ToolError, "public range"):
                await aiyu.reelshort_episode(None, 9)
            fetch.assert_awaited_once()

    async def test_missing_public_range_stops_at_catalog(self):
        with patch("aiyu.get", return_value=page(total=77).encode()) as fetch:
            with self.assertRaisesRegex(ToolError, "public episode range"):
                await aiyu.reelshort_episode(None, 6)
            fetch.assert_awaited_once()

    def test_manifest_preserves_fractional_seconds_for_verification(self):
        manifest = MANIFEST.replace(b"#EXTINF:6,", b"#EXTINF:6.875,")
        _, seconds = aiyu.segments(PLAYLIST, manifest, 11)
        self.assertEqual(seconds, 11.875)

    async def test_redirect_is_not_followed(self):
        def handle(request):
            self.assertEqual(request.url.host, aiyu.CDN)
            return httpx.Response(302, headers={"Location": "https://other.test/file"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaisesRegex(ToolError, "HTTP 302"):
                await aiyu.get(client, PLAYLIST)

    async def test_reject_wrong_chapter(self):
        wrong = page(serial_number=1, chapter_id="wrong", duration=11, video_url=PLAYLIST)
        with patch("aiyu.get", side_effect=[catalog().encode(), wrong.encode()]):
            with self.assertRaisesRegex(ToolError, "identity"):
                await aiyu.reelshort_episode(None, 6)

    def test_refuse_protected_partial_or_untrusted_playlists(self):
        for body in (MANIFEST.replace(b"a.ts", b"#EXT-X-KEY:METHOD=AES-128\na.ts"),
                     MANIFEST.replace(b"b.ts", b"https://other.test/b.ts"),
                     MANIFEST.replace(b"#EXT-X-ENDLIST", b""),
                     MANIFEST.replace(b"#EXTINF:5,", b"#EXTINF:1,")):
            with self.assertRaises(ToolError):
                aiyu.segments(PLAYLIST, body, 11)

    async def test_hongguo_mp4_is_copied_unchanged(self):
        data = {"@graph": [{"@type": "VideoObject", "name": "Drama 第1集", "duration": "PT1M12S",
                            "contentUrl": "https://hongguoduanju.com/video/public/test/360p.mp4"}]}
        html = f'<script type="application/ld+json">{json.dumps(data)}</script>'.encode()
        with TemporaryDirectory() as directory, patch("aiyu.get", side_effect=[html, b"mp4-data"]):
            out = Path(directory, "001.mp4")
            _, duration = await aiyu.hongguo_first(None, "Drama", out)
            self.assertEqual((duration, out.read_bytes()), (72, b"mp4-data"))

    async def test_partial_or_missing_stream_is_rejected(self):
        for audio in ([], [{"codec_type": "audio", "duration": "46.8"}]):
            stream = {"codec_type": "video", "duration": "49.92"}
            probe = json.dumps({"streams": [stream, *audio]})
            with patch("aiyu.run_media", AsyncMock(return_value=probe)):
                with self.assertRaisesRegex(ToolError, "Unexpected audio"):
                    await aiyu.verify(Path("out.mp4"), 50)

    async def test_failure_leaves_no_partial_file(self):
        with TemporaryDirectory() as directory, patch("aiyu.shutil.which", return_value="bin"), \
             patch("aiyu.download_hls", return_value=("source", 50)), \
             patch("aiyu.verify", side_effect=ToolError("Incomplete video")):
            with self.assertRaisesRegex(ToolError, "Incomplete video"):
                await aiyu.download_episode(URL, 6, directory)
            self.assertEqual(list(Path(directory).iterdir()), [])
