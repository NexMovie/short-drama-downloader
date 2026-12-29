import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from mcp.server.mcpserver.exceptions import ToolError

from aiyu import download_episode, encode, resolve_series
from server import create_server


URL = "https://hongguoduanju.com/player/7704199196974255128"
SOURCE = "https://aiyushort.com/video/129903"


class EpisodeTest(unittest.IsolatedAsyncioTestCase):
    def test_only_known_hongguo_series_or_direct_aiyu_links(self):
        self.assertEqual(resolve_series(URL)[0], SOURCE)
        self.assertEqual(resolve_series(SOURCE + "/"), (SOURCE, None))
        for url in (URL + "1", SOURCE + "/other", "https://aiyushort.com.evil.example/video/129903"):
            with self.assertRaises(ToolError):
                resolve_series(url)

    def test_xunye_listing_matches_player_and_detail(self):
        for path in ("player/", "detail?series_id="):
            url = f"https://hongguoduanju.com/{path}7537619603967462425"
            self.assertEqual(resolve_series(url), ("https://aiyushort.com/video/37724", "驯野"))

    async def test_mcp_selects_one_episode_and_preserves_existing_file(self):
        server = create_server()
        with TemporaryDirectory() as directory:
            args = {"url": URL, "episode": 6, "output_dir": directory}
            with patch("aiyu.record", return_value=("Drama", 49.92)) as record, \
                 patch("aiyu.encode") as convert, patch("aiyu.shutil.which", return_value="bin"):
                def write_file(recording, output, duration):
                    output.write_bytes(b"validated")
                    return {"duration_seconds": duration}
                convert.side_effect = write_file
                result = (await server.call_tool("download_aiyu_episode", args)).structured_content
                self.assertEqual(result["source_url"], SOURCE)
                self.assertEqual(record.await_args.args[2], 6)
                destination = Path(directory, "006.mp4")
                self.assertEqual(result["output_path"], str(destination))
                with self.assertRaisesRegex(ToolError, "already exists"):
                    await download_episode(URL, 6, directory)
                self.assertEqual(destination.read_bytes(), b"validated")
                record.assert_awaited_once()

    async def test_partial_or_missing_stream_is_rejected(self):
        for audio in ([], [{"codec_type": "audio", "duration": "46.8"}]):
            stream = {"codec_type": "video", "duration": "49.92"}
            probe = json.dumps({"streams": [stream, *audio]})
            with patch("aiyu.run_media", AsyncMock(side_effect=[b"", probe])):
                with self.assertRaisesRegex(ToolError, "Incomplete audio"):
                    await encode(Path("capture.webm"), Path("out.mp4"), 49.92)

    async def test_failure_leaves_no_partial_file(self):
        with TemporaryDirectory() as directory, patch("aiyu.shutil.which", return_value="bin"), \
             patch("aiyu.record", return_value=("Drama", 50)), \
             patch("aiyu.encode", side_effect=ToolError("Incomplete video")):
            with self.assertRaisesRegex(ToolError, "Incomplete video"):
                await download_episode(SOURCE, 6, directory)
            self.assertEqual(list(Path(directory).iterdir()), [])
