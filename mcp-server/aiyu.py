"""Direct downloads for verified series matches. Never start or capture playback."""

import asyncio
import json
import math
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

import httpx
from mcp.server.mcpserver.exceptions import ToolError


# Hongguo ID -> (Aiyu ID, original title)
SERIES = {
    "7537619603967462425": ("37724", "驯野"),
    "7704199196974255128": ("129903", "姐妹话事人：我的婆婆我罩着"),
}
REELSHORT = "https://www.reelshort.com"
BOOK = "68bfd6a681d521b91500ed80"
EDITION = "囚愛京圈太子：姐弟戀風暴"
CDN = "v-mps.crazymaplestudios.com"


def resolve_series(url: str) -> tuple[str, str]:
    for hongguo, (aiyu, title) in SERIES.items():
        if url.removesuffix("/") in (
            f"https://aiyushort.com/video/{aiyu}",
            f"https://hongguoduanju.com/player/{hongguo}",
            f"https://hongguoduanju.com/detail?series_id={hongguo}",
        ):
            return aiyu, title
    raise ToolError("No verified direct source for this series. Use download_video with a public media URL.")


async def get(client: httpx.AsyncClient, url: str, *, referer: str | None = None) -> bytes:
    # No redirects to untrusted hosts. Never include signed URLs in MCP errors.
    for attempt in range(3):
        try:
            response = await client.get(url, headers={"Referer": referer} if referer else {})
            response.raise_for_status()
            return response.content
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status < 500 or attempt == 2:
                raise ToolError(f"Direct source returned HTTP {status}.") from None
        except httpx.TransportError:
            if attempt == 2:
                raise ToolError("Direct source unavailable after three attempts.") from None
        await asyncio.sleep(0.5 * 2**attempt)
    raise AssertionError("unreachable")


def page_data(html: bytes) -> dict:
    script = re.search(rb'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    try:
        data = json.loads(script[1])["props"]["pageProps"]["data"] if script else None
    except (KeyError, TypeError, ValueError):
        data = None
    if not isinstance(data, dict) or data.get("book_id") != BOOK or data.get("book_title") != EDITION:
        raise ToolError("Could not verify the ReelShort edition of 驯野.")
    return data


async def reelshort_episode(client: httpx.AsyncClient, number: int) -> tuple[str, str, int]:
    page = await get(client, f"{REELSHORT}/zh-TW/movie/{EDITION.replace('：', '-')}-{BOOK}")
    series = page_data(page)
    if series.get("total") != 77 or not 1 <= number <= 77:
        raise ToolError("Expected a valid episode of the 77-episode edition of 驯野.")
    paid_start = series.get("paid_start")
    if not isinstance(paid_start, int) or paid_start < 1:
        raise ToolError("Could not verify ReelShort's public episode range.")
    if number >= paid_start:
        raise ToolError(f"Episode {number} is outside ReelShort's public range "
                        f"(1–{paid_start - 1}). No recording attempted.")
    link = re.search(rf'href="(/zh-TW/episodes/episode-{number}-[^"/?]+-{BOOK}-([a-z0-9]+))"',
                     page.decode())
    if not link:
        raise ToolError(f"No published link for episode {number}.")
    source = REELSHORT + link[1]
    data = page_data(await get(client, source))
    if data.get("serial_number") != number or data.get("chapter_id") != link[2]:
        raise ToolError("Episode identity mismatch.")
    playlist = data.get("video_url")
    duration = data.get("duration")
    if not playlist or not isinstance(duration, int) or duration <= 0:
        raise ToolError("No full direct stream available for this episode.")
    return source, checked_url(playlist, ".m3u8"), duration


def checked_url(url: str, suffix: str) -> str:
    parsed = httpx.URL(url)
    if (parsed.scheme != "https" or parsed.host != CDN or parsed.userinfo or parsed.port
            or not parsed.path.endswith(suffix)):
        raise ToolError("Unexpected media host or format.")
    return str(parsed)


def segments(playlist: str, body: bytes, duration: int) -> tuple[list[str], float]:
    lines = [s.strip() for s in body.decode("utf-8-sig").splitlines() if s.strip()]
    if not lines or lines[0] != "#EXTM3U" or lines[-1] != "#EXT-X-ENDLIST":
        raise ToolError("Expected a complete on-demand HLS playlist.")
    if any(s.startswith(("#EXT-X-KEY", "#EXT-X-SESSION-KEY", "#EXT-X-BYTERANGE",
                         "#EXT-X-MAP", "#EXT-X-STREAM-INF", "#EXT-X-GAP")) for s in lines):
        raise ToolError("Encrypted or unsupported playlist. No recording attempted.")
    links = [checked_url(urljoin(playlist, s), ".ts") for s in lines if not s.startswith("#")]
    try:
        lengths = [float(s[8:].split(",")[0]) for s in lines if s.startswith("#EXTINF:")]
    except ValueError:
        raise ToolError("Invalid HLS segment duration.") from None
    # The catalog reports whole seconds, while the playlist preserves fractions.
    seconds = sum(lengths)
    if (not links or len(links) != len(lengths) or any(t <= 0 for t in lengths)
            or not math.isclose(seconds, duration, abs_tol=1.0)):
        raise ToolError("Playlist is incomplete or a preview.")
    return links, seconds


async def run_media(*args: str) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await proc.communicate()
    except asyncio.CancelledError:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise
    if proc.returncode:
        raise ToolError(f"{args[0]} failed: {stderr.decode(errors='replace')[-400:]}")
    return stdout


async def download_hls(client: httpx.AsyncClient, episode: int, output: Path) -> tuple[str, float]:
    source, playlist, duration = await reelshort_episode(client, episode)
    links, manifest_seconds = segments(playlist, await get(client, playlist, referer=source), duration)
    transport = output.with_suffix(".ts")
    with transport.open("xb") as fp:
        for i in range(0, len(links), 4):
            group = await asyncio.gather(
                *(get(client, u, referer=source) for u in links[i:i + 4]), return_exceptions=True
            )
            for part in group:
                if isinstance(part, BaseException):
                    raise part
                if not part.startswith(b"\x47") or len(part) % 188:
                    raise ToolError("Invalid or incomplete MPEG-TS segment.")
                fp.write(part)
    await run_media("ffmpeg", "-v", "error", "-xerror", "-f", "mpegts", "-i", str(transport),
                    "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-movflags", "+faststart", str(output))
    return source, manifest_seconds


async def hongguo_first(client: httpx.AsyncClient, title: str, output: Path) -> tuple[str, int]:
    source = "https://hongguoduanju.com/player/7704199196974255128"
    html = (await get(client, source)).decode()
    for script in re.findall(r'<script [^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        for item in json.loads(script).get("@graph", []):
            if item.get("@type") != "VideoObject" or item.get("name") != f"{title} 第1集":
                continue
            media = item.get("contentUrl", "")
            duration = re.fullmatch(r"PT(?:(\d+)M)?(\d+)S", item.get("duration", ""))
            if duration and re.fullmatch(r"https://hongguoduanju\.com/video/public/[\w-]+/\d+p\.mp4", media):
                output.write_bytes(await get(client, media, referer=source))
                return source, int(duration[1] or 0) * 60 + int(duration[2])
    raise ToolError("No matching public MP4 on Hongguo.")


async def verify(output: Path, duration: float) -> dict:
    data = json.loads(await run_media(
        "ffprobe", "-v", "error", "-f", "mov", "-show_entries",
        "stream=codec_type,width,height,duration", "-of", "json", str(output),
    ))
    streams = {s["codec_type"]: s for s in data["streams"]}
    for kind in ("video", "audio"):
        length = float(streams.get(kind, {}).get("duration", 0))
        if not math.isclose(length, duration, abs_tol=1.0):
            raise ToolError(f"Unexpected {kind} duration: got {length:.2f}s, expected {duration}s.")
    await run_media("ffmpeg", "-v", "error", "-xerror", "-f", "mov", "-i", str(output),
                    "-map", "0:v", "-map", "0:a", "-f", "null", "-")
    video = streams["video"]
    return {"duration_seconds": float(video["duration"]), "width": video["width"],
            "height": video["height"], "bytes": output.stat().st_size}


async def download_episode(url: str, episode: int, output_dir: str | None = None) -> dict:
    key, title = resolve_series(url)
    if key != "37724" and episode != 1:
        raise ToolError("Only episode 1 has a verified public MP4 for this title. No recording attempted.")
    folder = (Path(output_dir).expanduser() if output_dir else Path.home() / "Downloads" / title / "direct")
    destination = folder.absolute() / f"{episode:03d}.mp4"
    if destination.exists():
        raise ToolError(f"File already exists: {destination}. Choose another output_dir.")
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        raise ToolError("Install ffmpeg and ffprobe on the MCP server PATH.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        async with asyncio.timeout(600), httpx.AsyncClient(timeout=35) as client:
            with TemporaryDirectory(dir=folder) as tmp:
                output = Path(tmp) / "episode.mp4"
                if key == "37724":
                    source, duration = await download_hls(client, episode, output)
                    method = "direct_hls"
                else:
                    source, duration = await hongguo_first(client, title, output)
                    method = "direct_mp4"
                info = await verify(output, duration)
                os.link(output, destination)
    except TimeoutError as exc:
        raise ToolError("Direct download timed out.") from exc
    except OSError as exc:
        raise ToolError(f"Cannot save episode: {exc}") from exc
    return {"title": title, "episode": episode, "source_url": source, "output_path": str(destination),
            "method": method, **info}
