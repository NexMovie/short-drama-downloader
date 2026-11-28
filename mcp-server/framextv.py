"""Resolve movie links using the stream endpoint used by FrameXTV's embedded player."""

import asyncio
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
from mcp.server.mcpserver.exceptions import ToolError


STREAM_API = "https://api.framextv.pro/api/stream"
# These are the playlist origins used by the Giant and Royal Champion players.
PLAYLIST_HOSTS = {
    "img1.fcxmb.com", "img.fcxmb.com", "shrek.dragonballzfans.xyz",
    "frappe.hybrows.workers.dev", "api.framextv.pro",
}


def movie_id_from_url(url: str) -> str:
    page = urlsplit(url)
    match = re.fullmatch(r"/(?:watch|embed)/([0-9]+)/?", page.path)
    query = parse_qs(page.query)
    if (page.scheme not in {"http", "https"} or page.hostname != "framextv.cc"
            or not match or query.get("type", ["movie"]) != ["movie"]
            or {"season", "episode"} & query.keys()):
        raise ToolError("Expected a FrameXTV movie URL such as https://framextv.cc/watch/1595124.")
    return match[1]


async def read_prefix(client: httpx.AsyncClient, url: str, limit: int) -> bytes:
    """Read only enough of a known player resource to identify it."""
    try:
        target = httpx.URL(url)
        if (target.scheme != "https" or target.host not in PLAYLIST_HOSTS
                or target.port is not None or target.userinfo):
            return b""
        async with client.stream("GET", target, follow_redirects=False, timeout=5) as response:
            if not response.is_success:
                return b""
            async for chunk in response.aiter_bytes(chunk_size=limit):
                return chunk
    except (httpx.HTTPError, httpx.InvalidURL):
        pass
    return b""


async def has_playable_segment(client: httpx.AsyncClient, url: str) -> bool:
    # A master playlist points to a media playlist, which points to segments.
    for _ in range(2):
        data = await read_prefix(client, url, 65536)
        lines = data.decode("utf-8-sig", errors="replace").splitlines()
        if not lines or lines[0] != "#EXTM3U":
            return False
        # A prefix ending mid-line must never be used as a signed URL.
        if len(data) == 65536 and not data.endswith(b"\n"):
            lines.pop()
        tag = ""
        for line in lines[1:]:
            if line.startswith(("#EXT-X-STREAM-INF:", "#EXTINF:")):
                tag = line
            elif tag and line and not line.startswith("#"):
                url = urljoin(url, line)
                break
        else:
            return False
        if tag.startswith("#EXTINF:"):
            sample = await read_prefix(client, url, 512)
            return bool(sample.strip()) and not sample.lstrip().startswith((b"<", b"{", b"["))
    return False


async def resolve_movie_playlist(client: httpx.AsyncClient, url: str) -> dict[str, str]:
    movie_id = movie_id_from_url(url)
    checked = set()
    try:
        async with asyncio.timeout(45):
            for provider in ("giant", "royal_champion"):
                try:
                    response = await client.get(
                        STREAM_API, params={"type": "movie", "id": movie_id, "provider": provider},
                        timeout=8,
                    )
                    response.raise_for_status()
                    payload = response.json()
                except (httpx.HTTPError, ValueError):
                    continue
                sources = payload.get("sources") if isinstance(payload, dict) else None
                if not isinstance(sources, list):
                    continue
                for source in sources:
                    if not isinstance(source, dict) or source.get("type") != "hls":
                        continue
                    playlist = source.get("url")
                    if not isinstance(playlist, str) or playlist in checked:
                        continue
                    checked.add(playlist)
                    if await has_playable_segment(client, playlist):
                        return {"movie_id": movie_id, "m3u8_url": playlist, "provider": provider}
    except TimeoutError as exc:
        raise ToolError(f"FrameXTV timed out resolving movie {movie_id}. Try again later.") from exc
    raise ToolError(f"No verified HLS playlist available for FrameXTV movie {movie_id}.")
