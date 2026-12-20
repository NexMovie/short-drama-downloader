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
        match_both = re.search(r'/x/cover/([a-zA-Z0-9]+)/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_both:
            return match_both.group(1), match_both.group(2)

        match_cover = re.search(r'/x/cover/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_cover:
            return match_cover.group(1), None

        match_page = re.search(r'/x/page/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_page:
            return None, match_page.group(1)

        match_wetv_both = re.search(
            r'wetv\.vip/(?:[^?#]+/)?play/([a-zA-Z0-9]+)(?:-[^/?#]+)?/([a-zA-Z0-9]+)(?:-[^/?#]+)?',
            clean_url,
            re.I,
        )
        if match_wetv_both:
            return match_wetv_both.group(1), match_wetv_both.group(2)

        match_wetv_series = re.search(
            r'wetv\.vip/(?:[^?#]+/)?play/([a-zA-Z0-9]+)(?:-[^/?#]+)?/?(?:[?#]|$)',
            clean_url,
            re.I,
        )
        if match_wetv_series:
            return match_wetv_series.group(1), None

        cid_match = re.search(r'[?&]cid=([a-zA-Z0-9]+)', clean_url)
        vid_match = re.search(r'[?&]vid=([a-zA-Z0-9]+)', clean_url)
        return (cid_match.group(1) if cid_match else None), (vid_match.group(1) if vid_match else None)

    @staticmethod
    def parse_wetv_rsc_props(html: str) -> Optional[Dict[str, Any]]:
        chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S)
        if not chunks:
            return None
        decoded_parts = []
        for chunk in chunks:
            try:
                decoded_parts.append(json.loads(f'"{chunk}"'))
            except json.JSONDecodeError:
                continue
        decoded = "".join(decoded_parts)
        match = re.search(r'\{"locale":"[^"]+","cid":"[^"]*"', decoded)
        if not match:
            return None
        try:
            props, _ = json.JSONDecoder().raw_decode(decoded, match.start())
            return props if isinstance(props, dict) else None
        except json.JSONDecodeError:
            return None

    async def _get_wetv_content(
        self,
        client: httpx.AsyncClient,
        url: str,
        cid: Optional[str],
        vid: Optional[str],
    ) -> Optional[MovieContentResponse]:
        target_url = url
        if "wetv.vip" not in url.lower() or "/embed/" in url.lower():
            if cid and vid:
                target_url = f"https://wetv.vip/en/play/{cid}/{vid}"
            elif cid:
                target_url = f"https://wetv.vip/en/play/{cid}"
            elif vid:
                target_url = f"https://wetv.vip/embed/index.html?vid={vid}"

        res = await client.get(target_url, headers={**self.headers, "Referer": "https://wetv.vip/"}, follow_redirects=True)
        if res.status_code != 200:
            return None

        props = self.parse_wetv_rsc_props(res.text)
        if not props:
            return None

        album = props.get("album") or {}
        video = props.get("video") or {}
        resolved_cid = props.get("cid") or album.get("id") or cid
        title = album.get("title") or video.get("title") or "WeTV Video"
        description = album.get("description")
        poster = (
            album.get("new_pic_vt_country_calc")
            or album.get("new_pic_hz_country_calc")
            or video.get("pic_1280_720")
            or video.get("pic_496_280")
        )
        raw_episodes = props.get("episodes") or ([] if not video.get("id") else [video])
        episodes: List[EpisodeItem] = []
        for idx, ep in enumerate(raw_episodes):
            if not isinstance(ep, dict) or not ep.get("id"):
                continue
            ep_vid = ep["id"]
            ep_page_url = (
                f"https://wetv.vip/en/play/{resolved_cid}/{ep_vid}"
                if resolved_cid
                else f"https://wetv.vip/embed/index.html?vid={ep_vid}"
            )
            episodes.append(
                EpisodeItem(
                    episode_number=idx + 1,
                    title=ep.get("title") or f"Episode {idx + 1}",
                    thumbnail=ep.get("pic_1280_720") or ep.get("pic_496_280") or ep.get("pic_latest_hz") or poster,
                    duration=int(ep["duration"]) if ep.get("duration") else None,
                    stream_url=None,
                    quality="1080p",
                    page_url=ep_page_url,
                )
            )

        return MovieContentResponse(
            platform="tencent",
            title=title,
            slug=resolved_cid or vid or "wetv-video",
            description=description,
            poster=poster,
            total_episodes=len(episodes),
            source_url=url,
            episodes=episodes,
        )

    async def get_movie_content(self, url: str, episode: Optional[int] = None) -> MovieContentResponse:
        cid, vid = self.extract_ids(url)
        if not cid and not vid:
            raise ValueError(f"Could not extract Tencent Video CID or VID from URL: '{url}'")

        title = "Tencent Video"
        description = None
        poster = None
        episodes: List[EpisodeItem] = []

        async with httpx.AsyncClient(headers=self.headers, timeout=15.0) as client:
            if "wetv.vip" in url.lower():
                try:
                    wetv_content = await self._get_wetv_content(client, url, cid, vid)
                    if wetv_content and wetv_content.episodes:
                        return wetv_content
                except Exception as e:
                    logger.error(f"Error querying WeTV metadata for {url}: {e}")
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
