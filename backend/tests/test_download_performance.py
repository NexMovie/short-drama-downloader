"""Protect downloader settings at the real subprocess argument boundary."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from services.movie.tencent_service import TencentVideoService


class DownloadPerformanceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.service = TencentVideoService()
        self.proc = AsyncMock()
        self.proc.returncode = 0
        self.proc.communicate.return_value = (b"Download completed", b"")
        self.spawn = AsyncMock(return_value=self.proc)
        self.spawn_patch = patch("services.movie.tencent_service.asyncio.create_subprocess_exec", self.spawn)
        self.spawn_patch.start()
        self.addCleanup(self.spawn_patch.stop)
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    async def test_default_parallel_fragments_preserve_quality_url_and_output(self):
        url = "https://v.qq.com/x/page/c00460kchvk.html?token=a%2Bb&sign=a+b"
        result = await self.service.download_video(url, self.folder.name, "episode.mp4", proxy="http://proxy.test:8080")
        args = self.spawn.call_args.args
        self.assertEqual(args[args.index("--concurrent-fragments") + 1], "8")
        self.assertEqual(args[args.index("-f") + 1], "bestvideo+bestaudio/best")
        self.assertEqual(args[args.index("--merge-output-format") + 1], "mp4")
        self.assertEqual(args[args.index("-o") + 1], str(Path(self.folder.name) / "episode.mp4"))
        self.assertEqual(args[args.index("--proxy") + 1], "http://proxy.test:8080")
        self.assertEqual(args[-1], url)
        self.assertTrue(result["success"])

    async def test_parallel_fragment_setting_can_be_disabled_or_tuned(self):
        for workers in (1, 4, 16, 32):
            with self.subTest(workers=workers), patch.dict(os.environ, {"DOWNLOAD_CONCURRENT_FRAGMENTS": str(workers)}):
                await self.service.download_video("https://cdn.test/video.m3u8", self.folder.name)
                args = self.spawn.call_args.args
                self.assertEqual(args[args.index("--concurrent-fragments") + 1], str(workers))

    async def test_invalid_settings_fall_back_to_bounded_default(self):
        for value in ("", "0", "-1", "33", "100000", "abc", "1.5"):
            with self.subTest(value=value), patch.dict(os.environ, {"DOWNLOAD_CONCURRENT_FRAGMENTS": value}):
                await self.service.download_video("https://cdn.test/video.m3u8", self.folder.name)
                args = self.spawn.call_args.args
                self.assertEqual(args[args.index("--concurrent-fragments") + 1], "8")

    async def test_parallelism_does_not_turn_download_errors_into_success(self):
        self.proc.returncode = 1
        self.proc.communicate.return_value = (b"", b"HTTP Error 403: Forbidden")
        result = await self.service.download_video("https://cdn.test/video.m3u8", self.folder.name)
        self.assertFalse(result["success"])
        self.assertIn("403", result["error"])
        self.assertEqual(self.spawn.await_count, 1)


if __name__ == "__main__":
    unittest.main()
