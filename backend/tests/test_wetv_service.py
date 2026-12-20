"""Unit tests for WeTV (wetv.vip) URL parsing, RSC metadata extraction, and yt-dlp plugin wiring."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from services.movie.tencent_service import TencentVideoService


def _make_rsc_html(props: dict) -> str:
    payload = json.dumps(["$", "$L9d", None, props], separators=(",", ":"))
    escaped = json.dumps(f"9c:{payload}")[1:-1]
    return f'<html><body><script>self.__next_f.push([1,"{escaped}"])</script></body></html>'


class WeTvServiceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.service = TencentVideoService()

    def test_extract_ids_supports_wetv_and_vqq_urls(self):
        cases = [
            (
                "https://wetv.vip/en/play/9wcw50c08huomxh/z41029wg748-Tai_Sui",
                ("9wcw50c08huomxh", "z41029wg748"),
            ),
            (
                "https://wetv.vip/en/play/air11ooo2rdsdi3-Cute-Programmer/v0040pr89t9-EP1-Cute-Programmer",
                ("air11ooo2rdsdi3", "v0040pr89t9"),
            ),
            (
                "https://wetv.vip/en/play/u37kgfnfzs73kiu-You-Are-My-Glory",
                ("u37kgfnfzs73kiu", None),
            ),
            (
                "https://wetv.vip/embed/index.html?vid=z41029wg748",
                (None, "z41029wg748"),
            ),
            (
                "https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html",
                ("mzc00200mtosufd", "g4102i34lqo"),
            ),
        ]
        for url, expected in cases:
            with self.subTest(url=url):
                self.assertEqual(self.service.extract_ids(url), expected)

    def test_parse_wetv_rsc_props_extracts_album_and_episodes(self):
        html = _make_rsc_html(
            {
                "locale": "en",
                "cid": "9wcw50c08huomxh",
                "album": {
                    "id": "9wcw50c08huomxh",
                    "title": "Tai Sui",
                    "description": "Urban fantasy",
                    "new_pic_vt_country_calc": "https://pic.test/poster.jpg",
                },
                "video": {"id": "z41029wg748", "title": "Tai Sui", "duration": 2745},
                "episodes": [
                    {
                        "id": "z41029wg748",
                        "title": "Tai Sui",
                        "duration": 2745,
                        "pic_1280_720": "https://pic.test/thumb.jpg",
                    }
                ],
                "bffOrigin": "https://bff.wetv.vip",
            }
        )
        props = self.service.parse_wetv_rsc_props(html)
        self.assertIsNotNone(props)
        self.assertEqual(props["cid"], "9wcw50c08huomxh")
        self.assertEqual(props["album"]["title"], "Tai Sui")
        self.assertEqual(len(props["episodes"]), 1)

    async def test_download_video_passes_plugin_dir_for_wetv_urls(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = AsyncMock()
            proc.returncode = 0
            proc.communicate.return_value = (b"Done", b"")
            with patch(
                "services.movie.tencent_service.asyncio.create_subprocess_exec",
                AsyncMock(return_value=proc),
            ) as spawn, patch.dict(os.environ, {}, clear=True):
                url = "https://wetv.vip/en/play/9wcw50c08huomxh/z41029wg748-Tai_Sui"
                res = await self.service.download_video(url, folder, "tai-sui.mp4")
                self.assertTrue(res["success"])
                args = spawn.call_args.args
                self.assertIn("--plugin-dirs", args)
                plugin_path = Path(args[args.index("--plugin-dirs") + 1])
                self.assertTrue((plugin_path / "wetv_fix" / "yt_dlp_plugins" / "extractor" / "wetv_rsc.py").is_file())
                self.assertEqual(args[-1], url)


if __name__ == "__main__":
    unittest.main()
