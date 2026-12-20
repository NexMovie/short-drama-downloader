import asyncio
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from mcp.server.mcpserver.exceptions import ToolError

from api_client import DramaAPI, Settings
from server import create_server
from sevenmovies import SCRIPT, SevenMovies

URL = "https://7movies.la/movie/1170608/watch"


@unittest.skipUnless(shutil.which("node"), "7Movies requires Node.js")
class SevenMoviesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.script = Path(tmp.name) / "7movies" / "download.mjs"
        self.script.parent.mkdir()
        self.patch = patch("sevenmovies.SCRIPT", self.script)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        api = DramaAPI(Settings())
        self.addAsyncCleanup(api.aclose)
        self.server = create_server(api)

    async def test_offline_status_reports_only_local_parts(self):
        shutil.copy(SCRIPT, self.script)
        folder = self.script.parent.parent / "downloads/7movies/1170608"
        (folder / "parts").mkdir(parents=True)
        (folder / "720p.m3u8").write_text(
            '#EXTM3U\n#EXT-X-MAP:URI="https://example.invalid/init.mp4"\n'
            '#EXTINF:6,\nhttps://example.invalid/1.m4s\n'
            '#EXTINF:6,\nhttps://example.invalid/2.m4s\n#EXT-X-ENDLIST\n'
        )
        (folder / "parts/0000.mp4").write_bytes(b"init")
        (folder / "parts/0002.m4s").write_bytes(b"chunk")
        with patch("sevenmovies.asyncio.create_subprocess_exec") as start:
            for name, args in [("get_7movies_status", {}), ("download_7movies", {}), ("preview_7movies", {}),
                               ("download_7movies", {"refresh": True, "confirm_download": False})]:
                result = await self.server.call_tool(name, {"url": URL, **args})
                status = result.structured_content
                self.assertEqual(status["state"], "paused")
                self.assertEqual((status["saved_segments"], status["total_segments"]), (1, 2))
                self.assertEqual(status["cached_bytes"], 9)
                self.assertNotIn("example.invalid", str(status))
            start.assert_not_called()

    async def test_rejects_invalid_input_before_starting(self):
        for args in [{"url": "https://7movies.la.example/movie/123/watch"},
                     {"url": URL + "?x=1"}, {"url": URL, "confirm_download": "true"}]:
            with self.subTest(args=args), self.assertRaises(ToolError):
                await self.server.call_tool("download_7movies", args)

    async def test_start_deduplicates_and_stop_is_idempotent(self):
        # This local worker has no network or media code.
        self.script.write_text("""
          if (process.argv.includes('--json')) console.log('{"state":"not_started"}');
          else if (process.argv.includes('--download')) setTimeout(() => {}, 15000);
          else process.exit(2);
        """)
        args = {"url": URL.removesuffix("/watch"), "confirm_download": True}
        try:
            first = await self.server.call_tool("download_7movies", args)
            self.assertTrue(first.structured_content["started"])
            second = await self.server.call_tool("download_7movies", {**args, "url": URL + "/"})
            self.assertFalse(second.structured_content["started"])
            status = await self.server.call_tool("get_7movies_status", {"url": URL})
            self.assertEqual(status.structured_content["state"], "running")
        finally:
            stopped = await self.server.call_tool("stop_7movies", {"url": URL})
        self.assertTrue(stopped.structured_content["stopped"])
        again = await self.server.call_tool("stop_7movies", {"url": URL})
        self.assertFalse(again.structured_content["stopped"])

    async def test_preview_uses_only_bounded_command(self):
        with patch("sevenmovies._status", return_value={"state": "not_started"}), \
                patch("sevenmovies.asyncio.create_subprocess_exec") as start:
            result = await self.server.call_tool("preview_7movies", {
                "url": "https://7movies.la/movie/335797", "confirm_download": True,
            })
            self.assertTrue(result.structured_content["started"])
            self.assertEqual(start.await_args.args[2:], ("https://7movies.la/movie/335797/watch", "--preview"))

    async def test_failure_and_shutdown(self):
        self.script.write_text("""
          if (process.argv.includes('--json')) console.log('{"state":"paused"}');
          else if (process.argv.includes('--refresh')) setTimeout(() => {}, 15000);
          else { console.error('playlist expired'); process.exit(1); }
        """)
        manager = SevenMovies()
        self.addAsyncCleanup(manager.close)
        await manager.download(URL, confirm_download=True, refresh=False)
        await asyncio.wait_for(manager.jobs[URL].wait(), 3)
        result = await manager.status(URL)
        self.assertEqual(result["state"], "failed")
        self.assertIn("expired", result["error"])
        await manager.download(URL, confirm_download=True, refresh=True)
        worker = manager.jobs[URL]
        await manager.close()
        self.assertIsNotNone(worker.returncode)
