import re
import os
import json
import asyncio
import httpx
from typing import Dict, Any, List, Optional
from loguru import logger
from app.services.base import BaseMovieService
from app.schemas.movie import MovieContentResponse, EpisodeItem

class TencentService(BaseMovieService):
    """Scraper and stream resolver for Tencent Video (v.qq.com / wetv.vip)."""

    def __init__(self):
        super().__init__(platform_name="tencent")
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://v.qq.com/",
        }

    def extract_ids(self, url: str) -> tuple[Optional[str], Optional[str]]:
        clean_url = url.strip()
        match_both = re.search(r'/x/cover/([a-zA-Z0-9]+)/([a-zA-Z0-9]+)\.html', clean_url)
        if match_both:
            return match_both.group(1), match_both.group(2)

        match_cover = re.search(r'/x/cover/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_cover:
            return match_cover.group(1), None

        match_page = re.search(r'/x/page/([a-zA-Z0-9]+)\.html', clean_url)
        if match_page:
            return None, match_page.group(1)

        cid_match = re.search(r'[?&]cid=([a-zA-Z0-9]+)', clean_url)
        vid_match = re.search(r'[?&]vid=([a-zA-Z0-9]+)', clean_url)
        return (cid_match.group(1) if cid_match else None), (vid_match.group(1) if vid_match else None)

    async def get_movie_content(self, url: str, episode: Optional[int] = None) -> MovieContentResponse:
        cid, vid = self.extract_ids(url)
        if not cid and not vid:
            raise ValueError(f"Could not extract Tencent Video CID or VID from URL: '{url}'")

        title = "Tencent Video"
        description = None
        poster = None
        episodes: List[EpisodeItem] = []

        async with httpx.AsyncClient(headers=self.headers, timeout=15.0) as client:
            if cid:
                try:
                    res = await client.get(f"https://node.video.qq.com/x/api/float_vinfo2?cid={cid}")
                    if res.status_code == 200:
                        data = res.json()
                        c = data.get("c", {})
                        title = c.get("title") or title
                        description = c.get("description")
                        poster = c.get("pic")
                        video_ids = c.get("video_ids", [])

                        if not vid and video_ids:
                            vid = video_ids[0]

                        sem = asyncio.Semaphore(10)
                        async def fetch_ep(ep_vid: str, ep_num: int) -> EpisodeItem:
                            ep_title = f"Episode {ep_num}"
                            ep_thumb = f"http://puui.qpic.cn/vpic_cover/{ep_vid}/{ep_vid}_hz.jpg/160"
                            try:
                                async with sem:
                                    vid_res = await client.get(f"https://node.video.qq.com/x/api/float_vinfo2?vid={ep_vid}")
                                    if vid_res.status_code == 200:
                                        vc = vid_res.json().get("c", {})
                                        if vc.get("title"):
                                            ep_title = vc.get("title")
                                        if vc.get("pic"):
                                            ep_thumb = vc.get("pic")
                            except Exception:
                                pass
                            return EpisodeItem(
                                episode_number=ep_num,
                                title=ep_title,
                                thumbnail=ep_thumb,
                                stream_url=None,
                                quality="1080p",
                                page_url=f"https://v.qq.com/x/cover/{cid}/{ep_vid}.html"
                            )

                        ep_tasks = [fetch_ep(v_id, idx + 1) for idx, v_id in enumerate(video_ids)]
                        episodes = await asyncio.gather(*ep_tasks)
                except Exception as e:
                    logger.error(f"Error querying Tencent metadata for cid {cid}: {e}")
            elif vid:
                try:
                    res = await client.get(f"https://node.video.qq.com/x/api/float_vinfo2?vid={vid}")
                    if res.status_code == 200:
                        vc = res.json().get("c", {})
                        title = vc.get("title") or f"Tencent Video {vid}"
                        poster = vc.get("pic")
                        episodes = [
                            EpisodeItem(
                                episode_number=1,
                                title=title,
                                thumbnail=poster,
                                stream_url=None,
                                quality="1080p",
                                page_url=f"https://v.qq.com/x/page/{vid}.html"
                            )
                        ]
                except Exception as e:
                    logger.error(f"Error querying Tencent metadata for vid {vid}: {e}")

        return MovieContentResponse(
            platform="tencent",
            title=title,
            slug=cid or vid or "tencent-video",
            description=description,
            poster=poster,
            total_episodes=len(episodes),
            source_url=url,
            episodes=episodes
        )
