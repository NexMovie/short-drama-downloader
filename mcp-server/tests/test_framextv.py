import unittest

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from api_client import DramaAPI, Settings
from server import create_server


class FrameXTVTest(unittest.IsolatedAsyncioTestCase):
    async def test_falls_back_to_verified_extensionless_playlist(self):
        signed = "https://frappe.hybrows.workers.dev/?url=a%2Bb%26c&token=x%3D"
        broken = "https://img1.fcxmb.com/offline"
        requests = []

        def handle(request):
            requests.append(request)
            if request.url.path == "/api/stream":
                self.assertEqual(request.url.params["id"], "1595124")
                self.assertEqual(request.url.params["type"], "movie")
                candidate = broken if request.url.params["provider"] == "giant" else signed
                return httpx.Response(200, json={"sources": [{"type": "hls", "url": candidate}]})
            if str(request.url) == signed:
                return httpx.Response(200, text="#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1234\n720p.m3u8\n")
            if request.url.path == "/intro.ts":
                return httpx.Response(200, content=b"\x47\x40" * 256)
            if request.url.path == "/unavailable.ts":
                return httpx.Response(429, text="Unavailable")
            segment = "unavailable.ts" if str(request.url) == broken else "intro.ts"
            return httpx.Response(200, text=f"#EXTM3U\n#EXTINF:2,\n{segment}\n")

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            result = await create_server(api).call_tool("resolve_framextv_m3u8", {
                "url": "https://framextv.cc/embed/1595124?autoplay=1&origin=internal",
            })
        self.assertEqual(result.structured_content, {
            "movie_id": "1595124", "provider": "royal_champion", "m3u8_url": signed,
        })
        self.assertEqual(len(requests), 7)

    async def test_reports_unusable_sources(self):
        def handle(request):
            if request.url.host == "api.framextv.pro":
                return httpx.Response(200, json={"sources": [
                    {"type": "hls", "url": "https://img1.fcxmb.com/incomplete.m3u8"},
                ]})
            return httpx.Response(200, text="#EXTM3U\n#EXTINF:20,\n")

        async with DramaAPI(Settings(), transport=httpx.MockTransport(handle)) as api:
            with self.assertRaisesRegex(ToolError, "No verified HLS playlist"):
                await create_server(api).call_tool("resolve_framextv_m3u8", {
                    "url": "https://framextv.cc/watch/5",
                })

    async def test_invalid_input_makes_no_requests(self):
        def unexpected_request(request):
            self.fail(f"Unexpected request to {request.url}")

        async with DramaAPI(Settings(), transport=httpx.MockTransport(unexpected_request)) as api:
            server = create_server(api)
            for url in ("https://example.com/watch/123", "https://framextv.cc/watch/example",
                        "https://framextv.cc/watch/123?type=tv&season=1&episode=2"):
                with self.subTest(url=url), self.assertRaisesRegex(ToolError, "FrameXTV movie URL"):
                    await server.call_tool("resolve_framextv_m3u8", {"url": url})
