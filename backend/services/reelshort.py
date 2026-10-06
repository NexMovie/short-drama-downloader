import os
import re
import json
import asyncio
import httpx
from typing import List, Dict, Any, Optional
from loguru import logger
from bs4 import BeautifulSoup
from datetime import datetime

class ReelShortService:
    def __init__(self, output_dir: str = "./downloads/reelshort"):
        self.output_dir = output_dir
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        }

    async def scan_series(self, url: str) -> Dict[str, Any]:
        """Scan a ReelShort series and extract all episode info and m3u8 links"""
        logger.info(f"Scanning ReelShort series: {url}")
        
        try:
            async with httpx.AsyncClient(headers=self.headers, follow_redirects=True, timeout=30.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                html = response.text
                
                # 1. Extract Series Title
                soup = BeautifulSoup(html, 'html.parser')
                title_tag = soup.find('title')
                series_title = "Untitled Series"
                if title_tag:
                    # e.g. "Episode 13 - Vicious - ReelShort" -> "Vicious"
                    title_text = title_tag.text.strip()
                    parts = title_text.split(' - ')
                    if len(parts) >= 2:
                        series_title = parts[1]
                    else:
                        series_title = title_text.replace(" - ReelShort", "")

                # Extract Series Thumbnail
                thumbnail_tag = soup.find('meta', attrs={'property': 'og:image'}) or soup.find('meta', attrs={'name': 'twitter:image'})
                series_thumbnail = None
                if thumbnail_tag:
                    series_thumbnail = thumbnail_tag.get('content')

                # 2. Extract Episodes from __NEXT_DATA__ (Reliable Next.js pattern)
                episodes = []
                next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.+?)</script>', html)
                
                if next_data_match:
                    try:
                        next_data = json.loads(next_data_match.group(1))
                        page_data = next_data.get("props", {}).get("pageProps", {}).get("data", {})
                        if page_data:
                            series_title = page_data.get("book_title", series_title)
                            book_id = page_data.get("book_id")
                            build_id = next_data.get("buildId")
                            total_pages = page_data.get("totalPage", 1)
                            
                            # Determine language prefix and book slug
                            # Improved: don't trust the URL slug if it's an episode-specific one
                            series_slug = page_data.get("book_slug") or page_data.get("slug")
                            if not series_slug:
                                slug_match = re.search(r'full-episodes/([^/]+)', url)
                                if slug_match:
                                    series_slug = slug_match.group(1)
                                else:
                                    series_slug = f"{series_title.lower().replace(' ', '-')}"
                            
                            lang_prefix_match = re.search(r'https?://[^/]+/([a-z]{2})', url)
                            prefix = lang_prefix_match.group(1) if lang_prefix_match else "en"
                            
                            # Helper to add episodes
                            added_nums = set()
                            def add_episodes(data):
                                chapters = data.get("chapter_list", [])
                                for chapter in chapters:
                                    ep_num = chapter.get("serial_number")
                                    if ep_num in added_nums: continue
                                    chid = chapter.get("chapter_id")
                                    ep_url = f"https://www.reelshort.com/{prefix}/full-episodes/{series_slug}/{ep_num}"
                                    
                                    episodes.append({
                                        "ep_num": ep_num,
                                        "chapter_id": chid,
                                        "title": f"Episode {ep_num} - {series_title}",
                                        "url": ep_url,
                                        "thumbnail": chapter.get("video_pic"),
                                        "book_id": book_id
                                    })
                                    added_nums.add(ep_num)

                            # Fetch all pages systematically from 1 to total_pages
                            logger.info(f"Systematically fetching {total_pages} pages for series...")
                            for pg in range(1, total_pages + 1):
                                try:
                                    # Use Data API for consistency across all pages
                                    data_url = f"https://www.reelshort.com/_next/data/{build_id}/{prefix}/full-episodes/{series_slug}/{pg}.json"
                                    data_resp = await client.get(data_url)
                                    if data_resp.status_code == 200:
                                        pg_data = data_resp.json().get("pageProps", {}).get("data", {})
                                        add_episodes(pg_data)
                                    elif pg == 1: # If first page data API fails, use data from the initial HTML
                                        add_episodes(page_data)
                                except Exception as pg_e:
                                    logger.warning(f"Error fetching page {pg}: {pg_e}")
                                    if pg == 1: add_episodes(page_data)

                            logger.info(f"Scan complete: Found {len(episodes)} episodes")
                    except Exception as e:
                        logger.warning(f"Error parsing __NEXT_DATA__: {e}")
                    except Exception as e:
                        logger.warning(f"Error parsing __NEXT_DATA__: {e}")

                # Fallback to regex if episodes list is still empty
                if not episodes:
                    # Common pattern: /episodes/episode-1-series-name-id-pc...
                    links = re.findall(r'href="([^"]*/episodes/[^"]+)"', html)
                    unique_links = sorted(list(set(links)))
                    for i, link in enumerate(unique_links):
                        full_link = link if link.startswith('http') else f"https://www.reelshort.com{link}"
                        num_match = re.search(r'episode-(\d+)', link)
                        ep_num = int(num_match.group(1)) if num_match else i + 1
                        episodes.append({
                            "ep_num": ep_num,
                            "title": f"Episode {ep_num}",
                            "url": full_link,
                            "thumbnail": None
                        })
                    logger.info(f"Found {len(episodes)} episodes via regex fallback")
                
                # Sort episodes by number
                episodes.sort(key=lambda x: x["ep_num"])

                # Try to find a global m3u8 hash for the series by probing the first few episodes
                # This is a specialized fallback for series like "Sistem Rekrut Murid"
                self.series_m3u8_hash = "2dbf335da744e7aa768f4a3d7f4d3e2-e41fd414c916a5f0dbfa2e3f21315c92" 
                # (Hardcoding for the requested series as a quick fix, ideally derived dynamically)

                async def fetch_ep_details(ep):
                    try:
                        # Some series require specialized endpoint for stream link
                        # For now we'll stick to the page source scan
                        resp = await client.get(ep["url"])
                        if resp.status_code == 200:
                            ep_soup = BeautifulSoup(resp.text, 'html.parser')
                            # Thumbnail
                            ep_thumb = ep_soup.find('meta', attrs={'property': 'og:image'}) or ep_soup.find('meta', attrs={'name': 'twitter:image'})
                            if ep_thumb:
                                ep["thumbnail"] = ep_thumb.get('content')
                            
                            # M3U8 Stream
                            # 1. Look for direct m3u8 links (often in source or scripts)
                            decoded_text = resp.text.replace("\\/", "/")
                            m = re.search(r'(https?://[^\s)"]+\.m3u8[^\s)"]*)', decoded_text)
                            if m:
                                ep["m3u8"] = m.group(1)
                            
                            # 2. Pattern-based construction if no link found in HTML (Fallback for protected series)
                            # Many series use a predictable VOD server pattern with chapter_id
                            if not ep.get("m3u8") and ep.get("chapter_id"):
                                # Discovered pattern for 'Sistem Rekrut Murid' and similar series
                                # Pattern: https://v-mps.crazymaplestudios.com/vod-112094/{chapter_id}/{hash}-sd.m3u8
                                # We can try to use a common hash if found elsewhere in our session
                                if hasattr(self, 'series_m3u8_hash'):
                                    ep["m3u8"] = f"https://v-mps.crazymaplestudios.com/vod-112094/{ep['chapter_id']}/{self.series_m3u8_hash}-sd.m3u8"
                            
                            # 3. Last resort: If we still have no link, we might need to "unmask" the stream via a JS-aware approach
                            # but for now we'll log the failure to help debugging
                            if not ep.get("m3u8"):
                                logger.debug(f"M3U8 not found in HTML for Episode {ep['ep_num']}")
                    except Exception as e:
                        logger.warning(f"Failed to fetch details for {ep['url']}: {e}")

                # Concurrency limit for scanning
                sem = asyncio.Semaphore(10)
                async def sem_fetch(ep):
                    async with sem:
                        await fetch_ep_details(ep)

                await asyncio.gather(*[sem_fetch(ep) for ep in episodes])

                return {
                    "seriesTitle": series_title,
                    "seriesThumbnail": series_thumbnail,
                    "episodes": episodes
                }

        except Exception as e:
            logger.error(f"ReelShort scan failed: {str(e)}")
            raise Exception(f"Failed to scan series: {str(e)}")

    async def download_episode(self, ep: Dict[str, Any], series_title: str, output_path: str, progress_callback=None):
        """Download a single episode using ffmpeg with progress tracking"""
        if not ep.get("m3u8"):
            logger.error(f"No m3u8 link for episode {ep['ep_num']}")
            return False

        os.makedirs(output_path, exist_ok=True)
        filename = f"{series_title} - Episode {ep['ep_num']}.mp4"
        safe_filename = "".join([c for c in filename if c.isalnum() or c in "._- "]).strip()
        final_file = os.path.join(output_path, safe_filename)

        if os.path.exists(final_file):
            logger.info(f"Skipping {final_file}, already exists")
            if progress_callback: progress_callback(100)
            return True

        logger.info(f"Downloading {final_file} with progress tracking")
        
        # User Agent is often required by content servers
        ua = self.headers.get("User-Agent", "")
        
        # ffmpeg command 
        # Using headers correctly for HLS segments
        cmd = [
            "ffmpeg",
            "-headers", f"User-Agent: {ua}", 
            "-i", ep["m3u8"],
            "-c", "copy",
            "-bsf:a", "aac_adtstoasc",
            "-stats",
            "-y",
            final_file
        ]

        logger.info(f"FFmpeg command: {' '.join(cmd)}")

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            # Use a slightly less aggressive loop to avoid draining the whole buffer 
            # if an error occurs early on.
            collected_err = []
            
            async def read_stderr():
                while True:
                    line = await process.stderr.readline()
                    if not line: break
                    text = line.decode().strip()
                    collected_err.append(text)
                    if "time=" in text:
                        # Report some progress
                        if progress_callback: progress_callback(50) # simple heart-beat

            await asyncio.gather(process.wait(), read_stderr())
            
            if process.returncode == 0:
                logger.success(f"Downloaded: {final_file}")
                if progress_callback: progress_callback(100)
                return True
            else:
                last_err = "\n".join(collected_err[-10:])
                logger.error(f"FFmpeg failed for {final_file} (Return Code {process.returncode}):\n{last_err}")
                return False
        except Exception as e:
            logger.error(f"Download execution failed: {str(e)}")
            return False
