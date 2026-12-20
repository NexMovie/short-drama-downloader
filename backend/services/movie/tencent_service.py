import re
import os
import sys
import shutil
import json
import asyncio
from pathlib import Path
import httpx
from typing import Dict, Any, List, Optional
from loguru import logger
from services.movie.movie_base import MovieContentResponse, EpisodeItem

_WETV_PLUGIN_DIR = Path(__file__).resolve().parents[2] / "yt_dlp_plugins"


class TencentVideoService:
    """
    Service for extracting metadata, episode catalogs, and streams from
    Tencent Video (v.qq.com / wetv.vip).
    """

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://v.qq.com/",
        }

    @staticmethod
    def _yt_dlp_executable() -> str:
        if shutil.which("yt-dlp"):
            return "yt-dlp"
        venv_bin = Path(sys.executable).with_name("yt-dlp")
        return str(venv_bin) if venv_bin.exists() else "yt-dlp"

    @staticmethod
    def _wetv_extra_args(url: str) -> List[str]:
        extra: List[str] = []
        if "wetv.vip" in url.lower() and _WETV_PLUGIN_DIR.is_dir():
            extra.extend(["--plugin-dirs", str(_WETV_PLUGIN_DIR)])
        cookies_file = os.getenv("WETV_COOKIES_FILE") or os.getenv("TENCENT_COOKIES_FILE")
        if cookies_file and os.path.isfile(cookies_file):
            extra.extend(["--cookies", cookies_file])
        return extra

    def extract_ids(self, url: str) -> tuple[Optional[str], Optional[str]]:
        """
        Extract cover_id (cid) and video_id (vid) from Tencent Video or WeTV URL.
        Formats supported:
        - https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html
        - https://v.qq.com/x/cover/mzc00200mtosufd.html
        - https://v.qq.com/x/page/g4102i34lqo.html
        - https://m.v.qq.com/x/m/play?cid=mzc00200mtosufd&vid=g4102i34lqo
        - https://wetv.vip/en/play/9wcw50c08huomxh/z41029wg748-Tai_Sui
        - https://wetv.vip/en/play/u37kgfnfzs73kiu-You-Are-My-Glory
        """
        clean_url = url.strip()

        # Cover + Episode: /x/cover/<cid>/<vid>.html
        match_both = re.search(r'/x/cover/([a-zA-Z0-9]+)/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_both:
            return match_both.group(1), match_both.group(2)

        # Cover only: /x/cover/<cid>.html
        match_cover = re.search(r'/x/cover/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_cover:
            return match_cover.group(1), None

        # Page only: /x/page/<vid>.html
        match_page = re.search(r'/x/page/([a-zA-Z0-9]+)(?:\.html)?', clean_url)
        if match_page:
            return None, match_page.group(1)

        # WeTV play episode: /play/<cid>-slug/<vid>-slug
        match_wetv_both = re.search(
            r'wetv\.vip/(?:[^?#]+/)?play/([a-zA-Z0-9]+)(?:-[^/?#]+)?/([a-zA-Z0-9]+)(?:-[^/?#]+)?',
            clean_url,
            re.I,
        )
        if match_wetv_both:
            return match_wetv_both.group(1), match_wetv_both.group(2)

        # WeTV play series: /play/<cid>-slug
        match_wetv_series = re.search(
            r'wetv\.vip/(?:[^?#]+/)?play/([a-zA-Z0-9]+)(?:-[^/?#]+)?/?(?:[?#]|$)',
            clean_url,
            re.I,
        )
        if match_wetv_series:
            return match_wetv_series.group(1), None

        # Query params: cid=... & vid=...
        cid_match = re.search(r'[?&]cid=([a-zA-Z0-9]+)', clean_url)
        vid_match = re.search(r'[?&]vid=([a-zA-Z0-9]+)', clean_url)
        cid = cid_match.group(1) if cid_match else None
        vid = vid_match.group(1) if vid_match else None

        return cid, vid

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

    async def _fetch_wetv_metadata(
        self,
        client: httpx.AsyncClient,
        url: str,
        cid: Optional[str],
        vid: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        target_url = url
        if "wetv.vip" not in url.lower() or "/embed/" in url.lower():
            if cid and vid:
                target_url = f"https://wetv.vip/en/play/{cid}/{vid}"
            elif cid:
                target_url = f"https://wetv.vip/en/play/{cid}"
            elif vid:
                target_url = f"https://wetv.vip/embed/index.html?vid={vid}"

        res = await client.get(
            target_url,
            headers={**self.headers, "Referer": "https://wetv.vip/"},
            follow_redirects=True,
        )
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

        return {
            "cid": resolved_cid,
            "title": title,
            "description": description,
            "poster": poster,
            "episodes": episodes,
        }

    @staticmethod
    def trigger_nordvpn(country: str = "hk") -> bool:
        """Trigger NordVPN macOS connection via deep link if NordVPN is installed."""
        import sys, subprocess
        if sys.platform == "darwin" and os.path.exists("/Applications/NordVPN.app"):
            logger.info(f"Triggering NordVPN connection to {country.upper()}...")
            subprocess.run(["open", f"nordvpn://connect?country={country}"], check=False)
            return True
        return False

    async def resolve_stream(self, video_url: str, proxy: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Attempt to resolve stream URL and formats using yt-dlp.
        Supports proxy configuration via parameter or environment variable TENCENT_PROXY.
        """
        proxy = proxy or os.getenv("TENCENT_PROXY") or os.getenv("HTTP_PROXY") or os.getenv("ALL_PROXY")
        
        cmd = [self._yt_dlp_executable(), "--dump-json", "--no-warnings", "--no-playlist"]
        cmd.extend(self._wetv_extra_args(video_url))
        if proxy:
            cmd.extend(["--proxy", proxy])
        cmd.append(video_url)

        try:
            logger.info(f"Resolving Tencent stream via yt-dlp: {video_url} (proxy: {'Yes' if proxy else 'No'})")
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=45.0)

            if proc.returncode == 0 and stdout:
                data = json.loads(stdout.decode("utf-8", errors="ignore"))
                stream_url = data.get("url")
                quality = data.get("format_note") or data.get("format") or "HD"
                duration = int(data.get("duration", 0)) if data.get("duration") else None
                return {
                    "stream_url": stream_url,
                    "quality": quality,
                    "duration": duration
                }
            else:
                err_text = stderr.decode("utf-8", errors="ignore")
                if "geo restriction" in err_text.lower():
                    logger.warning(f"Tencent Video geo-restriction detected for {video_url}.")
                    # Auto-connect NordVPN to Hong Kong if available and retry once
                    if not getattr(self, "_vpn_retried", False) and self.trigger_nordvpn("hk"):
                        self._vpn_retried = True
                        await asyncio.sleep(4)
                        res = await self.resolve_stream(video_url, proxy=proxy)
                        self._vpn_retried = False
                        return res
                else:
                    logger.warning(f"yt-dlp resolution failed: {err_text.strip()[:200]}")
                return None
        except Exception as e:
            logger.warning(f"Stream resolution error for {video_url}: {e}")
            return None

    async def get_movie_content(self, url: str, episode: Optional[int] = None, proxy: Optional[str] = None) -> MovieContentResponse:
        """
        Extract full movie/drama metadata, episode list, and available streaming links.
        """
        cid, vid = self.extract_ids(url)
        if not cid and not vid:
            raise ValueError(f"Could not extract Tencent Video CID or VID from URL: '{url}'")

        title = "Tencent Video"
        description = None
        poster = None
        episodes: List[EpisodeItem] = []

        async with httpx.AsyncClient(headers=self.headers, timeout=15.0) as client:
            # Case 0: WeTV international (wetv.vip)
            if "wetv.vip" in url.lower():
                try:
                    wetv_meta = await self._fetch_wetv_metadata(client, url, cid, vid)
                    if wetv_meta:
                        cid = wetv_meta.get("cid") or cid
                        title = wetv_meta.get("title") or title
                        description = wetv_meta.get("description")
                        poster = wetv_meta.get("poster")
                        episodes = wetv_meta.get("episodes") or []
                except Exception as e:
                    logger.error(f"Failed to query WeTV metadata for {url}: {e}")

            # Case 1: Series / Cover available (CID) on v.qq.com
            if not episodes and cid and "wetv.vip" not in url.lower():
                try:
                    res = await client.get(f"https://node.video.qq.com/x/api/float_vinfo2?cid={cid}")
                    if res.status_code == 200:
                        data = res.json()
                        c = data.get("c", {})
                        title = c.get("title") or title
                        description = c.get("description")
                        poster = c.get("pic")
                        video_ids = c.get("video_ids", [])

                        # If targeted vid wasn't in URL, use the first episode vid
                        if not vid and video_ids:
                            vid = video_ids[0]

                        # Concurrently fetch detailed episode titles with concurrency control
                        sem = asyncio.Semaphore(10)
                        async def fetch_ep_item(episode_vid: str, ep_num: int) -> EpisodeItem:
                            ep_title = f"Episode {ep_num}"
                            ep_thumb = f"http://puui.qpic.cn/vpic_cover/{episode_vid}/{episode_vid}_hz.jpg/160"
                            ep_url = f"https://v.qq.com/x/cover/{cid}/{episode_vid}.html"

                            try:
                                async with sem:
                                    vid_res = await client.get(f"https://node.video.qq.com/x/api/float_vinfo2?vid={episode_vid}")
                                    if vid_res.status_code == 200:
                                        vc = vid_res.json().get("c", {})
                                        if vc.get("title"):
                                            ep_title = vc.get("title")
                                        if vc.get("pic"):
                                            ep_thumb = vc.get("pic")
                            except Exception as err:
                                logger.debug(f"Could not fetch details for vid {episode_vid}: {err}")

                            return EpisodeItem(
                                episode_number=ep_num,
                                title=ep_title,
                                thumbnail=ep_thumb,
                                stream_url=None, # Will resolve if targeted
                                quality="1080p",
                                page_url=ep_url
                            )

                        ep_tasks = [fetch_ep_item(v_id, idx + 1) for idx, v_id in enumerate(video_ids)]
                        episodes = await asyncio.gather(*ep_tasks)
                except Exception as e:
                    logger.error(f"Failed to query Tencent float_vinfo2 for cid {cid}: {e}")

            # Case 2: Only VID provided on v.qq.com
            elif not episodes and vid and "wetv.vip" not in url.lower():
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
                    logger.error(f"Failed to query Tencent float_vinfo2 for vid {vid}: {e}")

        # Determine which episode to resolve stream for:
        # 1. Explicit episode index if provided
        # 2. Or find episode whose page_url contains the requested vid
        # 3. Otherwise default to the first episode
        target_ep_idx = 0
        if episode is not None and 1 <= episode <= len(episodes):
            target_ep_idx = episode - 1
        elif vid and episodes:
            for idx, ep in enumerate(episodes):
                if ep.page_url and (
                    f"/{vid}." in ep.page_url
                    or ep.page_url.endswith(f"/{vid}")
                    or f"vid={vid}" in ep.page_url
                ):
                    target_ep_idx = idx
                    break

        # Try resolving stream for the target episode
        if episodes:
            target_url = episodes[target_ep_idx].page_url or url
            stream_info = await self.resolve_stream(target_url, proxy=proxy)
            if stream_info:
                episodes[target_ep_idx].stream_url = stream_info.get("stream_url")
                if stream_info.get("quality"):
                    episodes[target_ep_idx].quality = stream_info.get("quality")
                if stream_info.get("duration"):
                    episodes[target_ep_idx].duration = stream_info.get("duration")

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

    async def download_video(
        self,
        url: str,
        output_dir: str = "./downloads/tencent",
        filename: Optional[str] = None,
        proxy: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Download video from Tencent Video using yt-dlp into output_dir.
        """
        os.makedirs(output_dir, exist_ok=True)
        proxy = proxy or os.getenv("TENCENT_PROXY") or os.getenv("HTTP_PROXY") or os.getenv("ALL_PROXY")

        # Native HLS/DASH can overlap fragment requests without lowering quality.
        # Keep the setting bounded: batch downloads multiply this connection count.
        try:
            fragment_workers = int(os.getenv("DOWNLOAD_CONCURRENT_FRAGMENTS", "8"))
            if not 1 <= fragment_workers <= 32:
                raise ValueError("out of range")
        except ValueError:
            logger.warning("DOWNLOAD_CONCURRENT_FRAGMENTS must be an integer from 1 to 32; using 8")
            fragment_workers = 8

        output_tmpl = os.path.join(output_dir, filename if filename else "%(title)s.%(ext)s")
        cmd = [
            self._yt_dlp_executable(),
            "-o", output_tmpl,
            "--no-playlist",
            "--concurrent-fragments", str(fragment_workers),
            "-f", "bestvideo+bestaudio/best",
            "--merge-output-format", "mp4"
        ]
        cmd.extend(self._wetv_extra_args(url))
        if proxy:
            cmd.extend(["--proxy", proxy])
        cmd.append(url)

        logger.info(f"Running download command: {' '.join(cmd)}")
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode == 0:
            return {
                "success": True,
                "message": "Download completed successfully",
                "output_dir": output_dir,
                "log": stdout.decode("utf-8", errors="ignore")[-500:]
            }
        else:
            err = stderr.decode("utf-8", errors="ignore")
            # Auto-connect NordVPN if geo-restriction is detected
            if "geo restriction" in err.lower() and self.trigger_nordvpn("hk"):
                logger.info("Geo-restriction detected. Triggered NordVPN Hong Kong. Retrying download...")
                await asyncio.sleep(4)
                retry_proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                r_stdout, r_stderr = await retry_proc.communicate()
                if retry_proc.returncode == 0:
                    return {
                        "success": True,
                        "message": "Download completed successfully after connecting NordVPN to Hong Kong",
                        "output_dir": output_dir,
                        "log": r_stdout.decode("utf-8", errors="ignore")[-500:]
                    }
                err = r_stderr.decode("utf-8", errors="ignore")

            return {
                "success": False,
                "error": err,
                "requires_proxy": "geo restriction" in err.lower()
            }
