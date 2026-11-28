import asyncio
import json
import os
from pathlib import Path
import sys
import unittest

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.mcpserver.exceptions import ToolError

from api_client import DramaAPI, Settings
from server import create_server


class ServerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.response = {"items": [], "total": 0}

        def handle(request):
            self.requests.append(request)
            return httpx.Response(200, json=self.response)

        self.api = DramaAPI(
            Settings(movie_api_base_url="https://catalog.test", backend_api_base_url="https://backend.test"),
            transport=httpx.MockTransport(handle),
        )
        self.server = create_server(self.api)

    async def asyncTearDown(self):
        await self.api.aclose()

    async def test_search_routes_to_catalog_and_encodes_filters(self):
        result = await self.server.call_tool("list_movies", {
            "search": "cat & dog", "genre": "romance", "page": 2, "limit": 5,
        })
        request = self.requests[-1]
        self.assertEqual(request.url.host, "catalog.test")
        self.assertEqual(request.url.path, "/api/v1/movie/list")
        self.assertEqual(dict(request.url.params), {
            "search": "cat & dog", "genre": "romance", "page": "2", "limit": "5",
        })
        self.assertEqual(result.structured_content, self.response)

    async def test_selected_episode_and_signed_url_are_preserved(self):
        url = "https://www.reelshort.com/episodes/example?token=a%2Bb&lang=en"
        await self.server.call_tool("get_movie_content", {"url": url, "episode": 2})
        self.assertEqual(self.requests[-1].url.params["url"], url)
        self.assertEqual(self.requests[-1].url.params["episode"], "2")

    async def test_download_uses_backend_body_and_long_timeout(self):
        self.response = {"success": True, "output_path": "./downloads"}
        args = {"url": "https://cdn.example.com/video.m3u8", "filename": "episode.mp4"}
        await self.server.call_tool("download_video", args)
        request = self.requests[-1]
        self.assertEqual(str(request.url), "https://backend.test/api/movie/download")
        self.assertEqual(request.method, "POST")
        self.assertEqual(json.loads(request.content), {**args, "output_dir": "./downloads"})
        self.assertEqual(request.extensions["timeout"]["read"], 600)

    async def test_backend_download_failure_is_a_tool_error(self):
        self.response = {"success": False, "message": "Download failed", "error": "ffmpeg missing"}
        with self.assertRaisesRegex(ToolError, "ffmpeg missing"):
            await self.server.call_tool("download_video", {"url": "https://example.com/video.mp4"})

    async def test_batch_download_matches_backend_episode_schema(self):
        episode = {"ep_num": 1, "title": "Episode 1", "url": "https://www.reelshort.com/episodes/one"}
        self.response = {"id": 42, "status": "pending"}
        await self.server.call_tool("download_reelshort", {"series_title": "Example", "episodes": [episode]})
        request = self.requests[-1]
        self.assertEqual(request.url.path, "/api/reelshort/download")
        body = json.loads(request.content)
        self.assertEqual(body["seriesTitle"], "Example")
        self.assertEqual(body["episodes"], [episode])
        await self.server.call_tool("get_task", {"task_id": 42})
        self.assertEqual(str(self.requests[-1].url), "https://backend.test/api/tasks/42")

    async def test_create_srt_starts_source_first_background_task(self):
        self.response = {"id": 12, "type": "SubtitleCreation", "status": "Pending"}
        result = await self.server.call_tool("create_srt", {
            "url": "https://v.qq.com/x/page/h33522xffjg.html", "language": "zh",
            "video_path": "/tmp/video.mp4", "initial_prompt": "周建国", "original_only": True,
        })
        request = self.requests[-1]
        self.assertEqual(str(request.url), "https://backend.test/api/subtitles")
        self.assertEqual(request.method, "POST")
        self.assertEqual(json.loads(request.content), {
            "url": "https://v.qq.com/x/page/h33522xffjg.html", "language": "zh",
            "video_path": "/tmp/video.mp4", "initial_prompt": "周建国", "original_only": True,
            "output_dir": "./downloads/subtitles",
        })
        self.assertEqual(result.structured_content["id"], 12)
        for arguments in ({"url": "file:///tmp/video.mp4"},
                          {"url": "https://example.com", "language": "all,.*"},
                          {"url": "https://example.com", "output_dir": ""}):
            with self.assertRaises(ToolError):
                await self.server.call_tool("create_srt", arguments)

    async def test_invalid_inputs_are_rejected_before_http(self):
        for tool, args in [
            ("list_movies", {"page": 0}),
            ("list_movies", {"limit": 101}),
            ("get_trending", {"limit": 51}),
            ("get_movie_content", {"url": "file:///etc/passwd"}),
            ("get_movie_content", {"url": "https://example.com", "episode": 0}),
            ("get_task", {"task_id": -1}),
            ("download_reelshort", {"series_title": "Example", "episodes": []}),
        ]:
            with self.subTest(tool=tool, args=args), self.assertRaises(ToolError):
                await self.server.call_tool(tool, args)
        self.assertEqual(self.requests, [])

    async def test_discovery_includes_descriptions_and_correct_write_annotations(self):
        tools = {tool.name: tool for tool in await self.server.list_tools()}
        self.assertEqual(len(tools), 18)
        for name, tool in tools.items():
            self.assertTrue(tool.description, name)
            self.assertEqual(tool.annotations.read_only_hint, name not in {"download_video", "download_reelshort", "create_srt"})
        self.assertFalse(tools["download_video"].annotations.idempotent_hint)
        self.assertEqual(tools["list_movies"].input_schema["properties"]["limit"]["maximum"], 100)

    async def test_other_routes_use_the_correct_service(self):
        cases = [
            ("list_platforms", {}, "catalog.test", "/api/v1/movie/supported-platforms"),
            ("detect_platform", {"url": "https://www.reelshort.com"}, "catalog.test", "/api/v1/movie/detect"),
            ("get_trending", {}, "catalog.test", "/api/v1/movie/trending"),
            ("list_genres", {}, "catalog.test", "/api/v1/movie/genres"),
            ("browse_catalog", {}, "catalog.test", "/api/v1/browse"),
            ("browse_shelf", {"url": "https://www.reelshort.com/shelf/one"}, "catalog.test", "/api/v1/browse/shelf"),
            ("list_browse_services", {}, "catalog.test", "/api/v1/browse/services"),
            ("list_languages", {}, "catalog.test", "/api/v1/browse/languages"),
            ("scan_reelshort", {"url": "https://www.reelshort.com/example"}, "backend.test", "/api/reelshort/scan"),
            ("list_tasks", {}, "backend.test", "/api/tasks"),
            ("get_statistics", {}, "backend.test", "/api/stats"),
        ]
        for name, args, host, path in cases:
            with self.subTest(tool=name):
                await self.server.call_tool(name, args)
                self.assertEqual(self.requests[-1].url.host, host)
                self.assertEqual(self.requests[-1].url.path, path)

    async def test_http_and_transport_errors_are_actionable_without_retrying(self):
        for response, message in [
            (httpx.Response(503, json={"detail": "Provider unavailable"}), "Provider unavailable"),
            (httpx.Response(502, text="<html>Bad Gateway</html>"), "502"),
            (httpx.Response(200, text="not JSON"), "JSON"),
        ]:
            with self.subTest(message=message):
                async with DramaAPI(Settings(), transport=httpx.MockTransport(lambda r: response)) as api:
                    with self.assertRaisesRegex(ToolError, message):
                        await create_server(api).call_tool("list_movies", {})

        for error, message in [(httpx.ConnectError("no connection"), "MOVIE_API_BASE_URL"),
                               (httpx.ReadTimeout("timeout"), "timed out")]:
            calls = []

            def fail(request):
                calls.append(request)
                raise error

            async with DramaAPI(Settings(), transport=httpx.MockTransport(fail)) as api:
                with self.assertRaisesRegex(ToolError, message):
                    await create_server(api).call_tool("list_movies", {})
            self.assertEqual(len(calls), 1)


class SettingsTest(unittest.TestCase):
    def test_base_urls_and_timeouts_are_validated(self):
        for kwargs in [
            {"movie_api_base_url": "file:///tmp/api"},
            {"backend_api_base_url": "https://example.com?query=true"},
            {"request_timeout": 0}, {"download_timeout": float("inf")},
        ]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Settings(**kwargs)


class StdioTest(unittest.IsolatedAsyncioTestCase):
    async def test_real_stdio_initialization_discovery_and_call(self):
        # This endpoint needs no upstream network: validation happens in the MCP process.
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(Path(__file__).resolve().parents[1] / "server.py")],
            env={**os.environ, "MOVIE_API_BASE_URL": "http://127.0.0.1:1", "BACKEND_API_BASE_URL": "http://127.0.0.1:1"},
        )
        async with asyncio.timeout(20):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    result = await session.initialize()
                    self.assertEqual(result.server_info.name, "short-drama-downloader")
                    tools = await session.list_tools()
                    self.assertEqual(len(tools.tools), 18)
                    self.assertIn("resolve_framextv_m3u8", {t.name for t in tools.tools})
                    bad_input = await session.call_tool("list_movies", {"limit": 101})
                    self.assertTrue(bad_input.is_error)
                    unavailable = await session.call_tool("list_movies", {})
                    self.assertTrue(unavailable.is_error)
                    self.assertIn("MOVIE_API_BASE_URL", unavailable.content[0].text)


if __name__ == "__main__":
    unittest.main()
