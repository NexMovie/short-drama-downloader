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

    async def test_parallel_downloads_are_bounded_ordered_and_keep_partial_results(self):
        active = peak = 0
        first_pair = asyncio.Event()

        async def handle(request):
            nonlocal active, peak
            self.requests.append(request)
            body = json.loads(request.content)
            active += 1
            peak = max(peak, active)
            if active == 2:
                first_pair.set()
            try:
                await asyncio.wait_for(first_pair.wait(), 1)
                await asyncio.sleep(0.01)
                if "blocked" in body["url"]:
                    return httpx.Response(200, json={"success": False, "error": "Provider blocked"})
                if "timeout" in body["url"]:
                    raise httpx.ReadTimeout("timeout")
                return httpx.Response(200, json={"success": True, "output_path": "/tmp/dramas"})
            finally:
                active -= 1

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            result = await create_server(api).call_tool("download_videos", {
                "videos": [{"url": "https://cdn.test/one?token=a%2Bb", "filename": "one.mp4"},
                           {"url": "https://cdn.test/blocked"},
                           {"url": "https://cdn.test/timeout"},
                           {"url": "https://cdn.test/four"}],
                "output_dir": "/tmp/dramas", "concurrency": 2, "proxy": "http://proxy.test:8080",
            })
        content = result.structured_content
        self.assertEqual(peak, 2)
        self.assertEqual(content["succeeded"], 2)
        self.assertEqual(content["failed"], 2)
        self.assertFalse(content["success"])
        self.assertEqual([r["index"] for r in content["results"]], [1, 2, 3, 4])
        self.assertIn("Provider blocked", content["results"][1]["error"])
        self.assertIn("may still be running", content["results"][2]["error"])
        self.assertEqual(len(self.requests), 4)  # No MCP retries on ambiguous writes.
        bodies = [json.loads(r.content) for r in self.requests]
        self.assertEqual(bodies[0]["url"], "https://cdn.test/one?token=a%2Bb")
        self.assertEqual(bodies[0]["filename"], "one.mp4")
        self.assertEqual(len({b["filename"] for b in bodies}), 4)
        for request, body in zip(self.requests, bodies):
            self.assertEqual(request.url.path, "/api/movie/download")
            self.assertEqual(request.extensions["timeout"]["read"], 600)
            self.assertEqual(body["output_dir"], "/tmp/dramas")
            self.assertEqual(body["proxy"], "http://proxy.test:8080")

    async def test_video_batch_rejects_conflicting_or_invalid_inputs_before_writes(self):
        video = {"url": "https://cdn.test/one"}
        for args in [
            {"videos": []}, {"videos": [video] * 21},
            {"videos": [video], "concurrency": 0},
            {"videos": [video], "concurrency": 5},
            {"videos": [{"url": "file:///etc/passwd"}]},
            {"videos": [{**video, "filename": "../one.mp4"}]},
            {"videos": [{**video, "filename": "%(title)s.mp4"}]},
            {"videos": [{**video, "filename": "one.mp4"}, {**video, "filename": "ONE.mp4"}]},
        ]:
            with self.subTest(args=args), self.assertRaises(ToolError):
                await self.server.call_tool("download_videos", args)
        self.assertEqual(self.requests, [])

    async def test_cancelled_batch_does_not_start_queued_downloads(self):
        started = asyncio.Event()

        async def handle(request):
            self.requests.append(request)
            started.set()
            await asyncio.Event().wait()

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            task = asyncio.create_task(create_server(api).call_tool("download_videos", {
                "videos": [{"url": "https://cdn.test/one"}, {"url": "https://cdn.test/two"}],
                "concurrency": 1,
            }))
            await asyncio.wait_for(started.wait(), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(len(self.requests), 1)

    async def test_successful_batches_generate_distinct_names_across_calls(self):
        self.response = {"success": True, "output_path": "./downloads"}
        for _ in range(2):
            result = await self.server.call_tool("download_videos", {"videos": [{"url": "https://cdn.test/one"}]})
            self.assertTrue(result.structured_content["success"])
            self.assertEqual(result.structured_content["succeeded"], 1)
            self.assertEqual(result.structured_content["failed"], 0)
        first, second = [json.loads(request.content)["filename"] for request in self.requests]
        self.assertNotEqual(first, second)

    async def test_reelshort_url_scans_and_submits_only_selected_episodes(self):
        episodes = [{"ep_num": i, "title": f"Episode {i}", "url": f"https://reelshort.com/episodes/{i}",
                     "m3u8": f"https://cdn.test/{i}.m3u8?token=a%2Bb"} for i in range(1, 4)]

        def handle(request):
            self.requests.append(request)
            if request.url.path.endswith("/scan"):
                return httpx.Response(200, json={"seriesTitle": "Example", "episodes": episodes})
            return httpx.Response(200, json={"id": 42, "status": "Pending"})

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            result = await create_server(api).call_tool("download_reelshort_url", {
                "url": "https://reelshort.com/full-episodes/example", "episode_numbers": [3, 1, 3],
                "output_path": "/tmp/series",
            })
        self.assertEqual(result.structured_content["id"], 42)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(json.loads(self.requests[0].content), {"url": "https://reelshort.com/full-episodes/example"})
        self.assertEqual(self.requests[1].url.path, "/api/reelshort/download")
        self.assertEqual(json.loads(self.requests[1].content), {
            "seriesTitle": "Example", "episodes": [episodes[0], episodes[2]], "outputPath": "/tmp/series",
        })

    async def test_reelshort_url_does_not_submit_empty_missing_or_invalid_episodes(self):
        episode = {"ep_num": 1, "title": "One", "url": "https://reelshort.com/episodes/one"}
        for scan, selection in [
            ({"seriesTitle": "Example", "episodes": []}, None),
            ({"seriesTitle": "Example", "episodes": [episode]}, [2]),
            ({"seriesTitle": "", "episodes": [episode]}, None),
            ({"seriesTitle": "Example", "episodes": [{**episode, "url": "file:///bad"}]}, None),
            ({"seriesTitle": "Example", "episodes": [episode, episode]}, None),
        ]:
            requests = []

            def handle(request):
                requests.append(request)
                return httpx.Response(200, json=scan)

            async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
                args = {"url": "https://reelshort.com/example"}
                if selection is not None:
                    args["episode_numbers"] = selection
                with self.subTest(scan=scan), self.assertRaises(ToolError):
                    await create_server(api).call_tool("download_reelshort_url", args)
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0].url.path, "/api/reelshort/scan")

    async def test_reelshort_url_omitted_selection_submits_all_and_propagates_submit_error(self):
        episodes = [{"ep_num": i, "title": str(i), "url": f"https://reelshort.com/episodes/{i}",
                     "m3u8": f"https://cdn.test/{i}.m3u8"}
                    for i in [2, 1]]

        def handle(request):
            self.requests.append(request)
            if request.url.path.endswith("/scan"):
                return httpx.Response(200, json={"seriesTitle": "Example", "episodes": episodes})
            return httpx.Response(503, json={"detail": "Backend busy"})

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            with self.assertRaisesRegex(ToolError, "Backend busy"):
                await create_server(api).call_tool("download_reelshort_url", {"url": "https://reelshort.com/example"})
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(json.loads(self.requests[1].content)["episodes"], [episodes[1], episodes[0]])

    async def test_reelshort_url_requires_resolved_streams_only_for_selected_episodes(self):
        episodes = [
            {"ep_num": 1, "title": "One", "url": "https://reelshort.com/episodes/one",
             "m3u8": "https://cdn.test/one.m3u8"},
            {"ep_num": 2, "title": "Two", "url": "https://reelshort.com/episodes/two"},
        ]

        def handle(request):
            self.requests.append(request)
            if request.url.path.endswith("/scan"):
                return httpx.Response(200, json={"seriesTitle": "Example", "episodes": episodes})
            return httpx.Response(200, json={"id": 42, "status": "Pending"})

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            server = create_server(api)
            with self.assertRaisesRegex(ToolError, "no resolved streams"):
                await server.call_tool("download_reelshort_url", {"url": "https://reelshort.com/example"})
            self.assertEqual(len(self.requests), 1)
            result = await server.call_tool("download_reelshort_url", {
                "url": "https://reelshort.com/example", "episode_numbers": [1],
            })
            self.assertEqual(result.structured_content["id"], 42)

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
            ("download_reelshort_url", {"url": "https://reelshort.com/example", "episode_numbers": []}),
            ("download_reelshort_url", {"url": "https://reelshort.com/example", "episode_numbers": [0]}),
        ]:
            with self.subTest(tool=tool, args=args), self.assertRaises(ToolError):
                await self.server.call_tool(tool, args)
        self.assertEqual(self.requests, [])

    async def test_discovery_includes_descriptions_and_correct_write_annotations(self):
        tools = {tool.name: tool for tool in await self.server.list_tools()}
        self.assertEqual(len(tools), 25)
        for name, tool in tools.items():
            self.assertTrue(tool.description, name)
            self.assertEqual(tool.annotations.read_only_hint, name not in {
                "download_video", "download_videos", "download_reelshort", "download_reelshort_url", "create_srt",
                "download_aiyu_episode", "download_7movies", "stop_7movies", "preview_7movies",
            })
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
                    self.assertEqual(len(tools.tools), 25)
                    self.assertIn("resolve_framextv_m3u8", {t.name for t in tools.tools})
                    self.assertTrue({"download_videos", "download_reelshort_url"} <= {t.name for t in tools.tools})
                    self.assertTrue({"get_7movies_status", "download_7movies", "stop_7movies", "preview_7movies"}
                                    <= {t.name for t in tools.tools})
                    bad_input = await session.call_tool("list_movies", {"limit": 101})
                    self.assertTrue(bad_input.is_error)
                    unavailable = await session.call_tool("list_movies", {})
                    self.assertTrue(unavailable.is_error)
                    self.assertIn("MOVIE_API_BASE_URL", unavailable.content[0].text)


if __name__ == "__main__":
    unittest.main()
