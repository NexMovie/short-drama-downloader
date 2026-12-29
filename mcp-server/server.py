"""Local stdio MCP server for Short Drama Downloader."""

from contextlib import asynccontextmanager
import asyncio
from typing import Annotated, Any
from uuid import uuid4

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import AfterValidator, BaseModel, Field, HttpUrl, StrictBool, ValidationError

from aiyu import download_episode
from api_client import DramaAPI, Settings
from framextv import resolve_movie_playlist
from sevenmovies import SevenMovies


def validate_url(value: str) -> str:
    HttpUrl(value)
    return value  # Preserve signed stream URLs exactly as provided.


WebURL = Annotated[str, AfterValidator(validate_url), Field(description="Absolute HTTP or HTTPS URL")]
SevenMoviesURL = Annotated[str, Field(pattern=r"^https://7movies\.la/movie/[0-9]{1,18}(/watch)?/?$")]
Page = Annotated[int, Field(ge=1)]
Limit = Annotated[int, Field(ge=1, le=100)]
PositiveID = Annotated[int, Field(ge=1)]


class ReelShortEpisode(BaseModel):
    ep_num: PositiveID
    title: str
    url: WebURL
    m3u8: WebURL | None = None
    thumbnail: WebURL | None = None


class VideoDownload(BaseModel):
    url: WebURL
    filename: Annotated[str, Field(
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,179}$",
        description="Plain filename, starting with a letter or number; no directories or yt-dlp templates",
    )] | None = None


class ReelShortScan(BaseModel):
    seriesTitle: Annotated[str, Field(min_length=1)]
    episodes: Annotated[list[ReelShortEpisode], Field(min_length=1)]


READ = ToolAnnotations(read_only_hint=True, open_world_hint=True)
WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True,
)


def create_server(api: DramaAPI | None = None) -> MCPServer:
    api = api if api is not None else DramaAPI(Settings.from_env())
    seven = SevenMovies()

    @asynccontextmanager
    async def lifespan(server):
        async with api:
            try:
                yield
            finally:
                await seven.close()

    mcp = MCPServer(
        "short-drama-downloader",
        instructions=(
            "Browse short dramas, resolve public episode streams, and download using the existing APIs. "
            "Use list_platforms and list_browse_services to discover providers. "
            "Use download_aiyu_episode for direct downloads of matched titles only. Never substitute a playback recording. "
            "For 7movies.la URLs use get_7movies_status offline and preview_7movies for a requested one-minute sample. Only call download_7movies "
            "with confirm_download=true when the user explicitly asks to transfer the movie now. "
            "Use stop_7movies to pause it. These tools run locally in this MCP session. "
            "For several known video/page URLs, use download_videos for bounded parallel downloads "
            "in one call; inspect each result and never blindly resubmit successful or timed-out items. "
            "Download paths refer to the backend machine. Streams can expire or be unavailable. "
            "To start a ReelShort series from a URL, prefer download_reelshort_url with explicit "
            "episode_numbers when only selected episodes are wanted; it scans and submits in one call. "
            "For ReelShort batch downloads, scan_reelshort returns episodes for download_reelshort; "
            "poll get_task using the returned task ID. "
            "create_srt checks original subtitles before Whisper and returns a task ID; "
            "poll get_task for SRT paths, provenance, and uncertainty review results."
        ),
        lifespan=lifespan,
    )

    @mcp.tool(annotations=WRITE)
    async def download_aiyu_episode(
        url: WebURL,
        episode: PositiveID,
        output_dir: Annotated[str, Field(min_length=1, max_length=4096)] | None = None,
    ) -> dict[str, Any]:
        """Download one public episode directly to MP4. Aiyu 37724 or Hongguo 7537619603967462425 selects the ReelShort edition of 驯野 (currently episodes 1–8). Aiyu 129903 or Hongguo 7704199196974255128 selects a public episode 1 MP4. Returns actual source_url and method. Never records, re-encodes or overwrites."""
        return await download_episode(url, episode, output_dir)

    @mcp.tool(annotations=READ)
    async def list_platforms() -> dict[str, Any]:
        """List supported movie providers with their IDs, names, and example URLs."""
        return {"platforms": await api.request("movie", "/api/v1/movie/supported-platforms")}

    @mcp.tool(annotations=READ)
    async def detect_platform(url: WebURL) -> dict[str, Any]:
        """Detect whether a drama URL belongs to a supported provider."""
        return await api.request("movie", "/api/v1/movie/detect", params={"url": url})

    @mcp.tool(annotations=READ)
    async def list_movies(
        search: str | None = None,
        genre: str | None = None,
        platform: str | None = None,
        page: Page = 1,
        limit: Limit = 20,
    ) -> dict[str, Any]:
        """Search and browse paginated dramas by title/description, genre, or platform ID. Omit platform for all."""
        return await api.request("movie", "/api/v1/movie/list", params={
            "search": search, "genre": genre, "platform": platform, "page": page, "limit": limit,
        })

    @mcp.tool(annotations=READ)
    async def get_trending(
        platform: str | None = None, limit: Annotated[int, Field(ge=1, le=50)] = 15,
    ) -> dict[str, Any]:
        """Get popular dramas, optionally filtered by a platform ID from list_platforms."""
        return await api.request("movie", "/api/v1/movie/trending", params={"platform": platform, "limit": limit})

    @mcp.tool(annotations=READ)
    async def list_genres(platform: str | None = None) -> dict[str, Any]:
        """List available drama genres and counts; pass a genre to list_movies to browse it."""
        return await api.request("movie", "/api/v1/movie/genres", params={"platform": platform})

    @mcp.tool(annotations=READ)
    async def get_movie_content(url: WebURL, episode: PositiveID | None = None) -> dict[str, Any]:
        """Get drama metadata and episode stream URLs. Set episode to resolve a fresh selected stream; null streams are unavailable."""
        return await api.request("movie", "/api/v1/movie/content", params={"url": url, "episode": episode})

    @mcp.tool(annotations=READ)
    async def resolve_framextv_m3u8(url: WebURL) -> dict[str, str]:
        """Get a fresh HLS playlist for a FrameXTV movie watch or embed URL. Open m3u8_url in an HLS player."""
        return await resolve_movie_playlist(api.client, url)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def get_7movies_status(url: SevenMoviesURL) -> dict[str, Any]:
        """Check local 7Movies progress, estimated remaining bytes and MP4 path offline. No network requests."""
        return await seven.status(url)

    @mcp.tool(annotations=WRITE)
    async def preview_7movies(
        url: SevenMoviesURL, confirm_download: StrictBool = False,
    ) -> dict[str, Any]:
        """Save only the first minute on explicit request with confirm_download=true. Limits new media to 24 MB per call, plus page traffic. Poll get_7movies_status for preview_path. Defaults to offline status."""
        return await seven.download(url, confirm_download=confirm_download, refresh=False, preview=True)

    @mcp.tool(annotations=WRITE)
    async def download_7movies(
        url: SevenMoviesURL, confirm_download: StrictBool = False, refresh: StrictBool = False,
    ) -> dict[str, Any]:
        """Default is offline status only. Set confirm_download=true only for an explicit request to start or resume a full movie now, potentially several GB. For a sample use preview_7movies. Set refresh=true to replace expired playlist links. Keep this MCP session open and poll get_7movies_status."""
        return await seven.download(url, confirm_download=confirm_download, refresh=refresh)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False,
                                          idempotent_hint=True, open_world_hint=False))
    async def stop_7movies(url: SevenMoviesURL) -> dict[str, Any]:
        """Stop this MCP session's 7Movies transfer for the watch URL. Keep saved parts for later resume."""
        return await seven.stop(url)

    @mcp.tool(annotations=READ)
    async def browse_catalog(service: str = "ReelShort", language: str = "English") -> dict[str, Any]:
        """Browse a provider's banners and category shelves. Discover values with list_browse_services and list_languages."""
        return await api.request("movie", "/api/v1/browse", params={"service": service, "language": language})

    @mcp.tool(annotations=READ)
    async def browse_shelf(url: WebURL, service: str = "ReelShort", page: Page = 1) -> dict[str, Any]:
        """Browse a shelf URL returned by browse_catalog. Shelf pagination is currently implemented for ReelShort."""
        return await api.request("movie", "/api/v1/browse/shelf", params={"url": url, "service": service, "page": page})

    @mcp.tool(annotations=READ)
    async def list_browse_services() -> dict[str, Any]:
        """List provider names accepted by browse_catalog."""
        return {"services": await api.request("movie", "/api/v1/browse/services")}

    @mcp.tool(annotations=READ)
    async def list_languages() -> dict[str, Any]:
        """List catalog language names accepted by browse_catalog."""
        return {"languages": await api.request("movie", "/api/v1/browse/languages")}

    @mcp.tool(annotations=WRITE)
    async def download_video(
        url: WebURL,
        output_dir: str = "./downloads",
        filename: str | None = None,
        proxy: WebURL | None = None,
    ) -> dict[str, Any]:
        """Download a video/stream URL through the backend and wait for its result. Writes files on the backend machine; relative paths use its working directory."""
        body = {"url": url, "output_dir": output_dir, "filename": filename, "proxy": proxy}
        result = await api.request(
            "backend", "/api/movie/download", method="POST",
            body={key: value for key, value in body.items() if value is not None}, download=True,
        )
        if not result.get("success"):
            raise ToolError(str(result.get("error") or result.get("message") or "Download failed"))
        return result

    @mcp.tool(annotations=WRITE)
    async def download_videos(
        videos: Annotated[list[VideoDownload], Field(min_length=1, max_length=20)],
        output_dir: Annotated[str, Field(min_length=1)] = "./downloads",
        concurrency: Annotated[int, Field(ge=1, le=4)] = 3,
        proxy: WebURL | None = None,
    ) -> dict[str, Any]:
        """Download 1–20 known video/stream/page URLs in one call, with 1–4 parallel requests (default 3). Waits for all results; allow a long client timeout. Returns ordered results, succeeded/failed counts, and success=false if any fail. Each item accepts url and optional unique plain filename; omitted filenames get unique batch names. Files belong to the backend. Timed-out downloads may still run; do not blindly retry. Concurrency is per call, not a global backend limit."""
        batch_id = uuid4().hex
        filenames = [video.filename or f"batch-{batch_id}-{index:03d}.mp4"
                     for index, video in enumerate(videos, 1)]
        if len({name.casefold() for name in filenames}) != len(filenames):
            raise ToolError("Batch filenames must be unique (case-insensitive); no downloads started.")
        semaphore = asyncio.Semaphore(concurrency)

        async def download_one(index: int, video: VideoDownload, filename: str) -> dict[str, Any]:
            async with semaphore:
                item = {"index": index, "url": video.url, "filename": filename}
                try:
                    result = await download_video(video.url, output_dir, filename, proxy)
                    return {**item, "success": True, "result": result}
                except ToolError as exc:
                    return {**item, "success": False, "error": str(exc)}

        results = await asyncio.gather(*(
            download_one(index, video, filename)
            for index, (video, filename) in enumerate(zip(videos, filenames), 1)
        ))
        succeeded = sum(item["success"] for item in results)
        return {"success": succeeded == len(results), "succeeded": succeeded,
                "failed": len(results) - succeeded, "results": results}

    @mcp.tool(annotations=READ)
    async def scan_reelshort(url: WebURL) -> dict[str, Any]:
        """Scan a ReelShort series URL for title and episodes in the format required by download_reelshort."""
        return await api.request("backend", "/api/reelshort/scan", method="POST", body={"url": url})

    @mcp.tool(annotations=WRITE)
    async def create_srt(
        url: WebURL,
        output_dir: Annotated[str, Field(min_length=1, max_length=4096)] = "./downloads/subtitles",
        language: Annotated[str, Field(pattern=r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]+)*$")] | None = None,
        video_path: Annotated[str, Field(min_length=1, max_length=4096)] | None = None,
        initial_prompt: Annotated[str, Field(max_length=2000)] | None = None,
        original_only: bool = False,
    ) -> dict[str, Any]:
        """Create SRT: check original source/embedded subtitles first, then Whisper large-v3 only if none match. Source errors stop the job. Returns a task ID; poll get_task for config.result or config.error. Paths belong to the local backend. language is a code such as zh or en; omit for detection. initial_prompt supplies names/vocabulary, not instructions. Whisper reports uncertain lines for review and does not guarantee accuracy. original_only disables Whisper."""
        body = {"url": url, "output_dir": output_dir, "language": language,
                "video_path": video_path, "initial_prompt": initial_prompt, "original_only": original_only}
        return await api.request("backend", "/api/subtitles", method="POST",
                                 body={key: value for key, value in body.items() if value is not None})

    @mcp.tool(annotations=WRITE)
    async def download_reelshort(
        series_title: Annotated[str, Field(min_length=1)],
        episodes: Annotated[list[ReelShortEpisode], Field(min_length=1)],
        output_path: str = "./downloads/reelshort",
    ) -> dict[str, Any]:
        """Start a ReelShort batch download using selected episodes from scan_reelshort. Writes on the backend machine; poll get_task with the returned ID."""
        return await api.request("backend", "/api/reelshort/download", method="POST", body={
            "seriesTitle": series_title,
            "episodes": [episode.model_dump(exclude_none=True) for episode in episodes],
            "outputPath": output_path,
        })

    @mcp.tool(annotations=WRITE)
    async def download_reelshort_url(
        url: WebURL,
        episode_numbers: Annotated[list[PositiveID], Field(min_length=1, max_length=500)] | None = None,
        output_path: Annotated[str, Field(min_length=1)] = "./downloads/reelshort",
    ) -> dict[str, Any]:
        """Scan a ReelShort series URL and start its download in one call. Pass episode_numbers for a subset; omit to download all scanned episodes. Missing requested episodes fail before submission. Returns a backend task ID; poll get_task for status. Writes files on the backend machine. Use scan_reelshort first when you need to review the episode list before choosing."""
        raw_scan = await scan_reelshort(url)
        try:
            scan = ReelShortScan.model_validate(raw_scan)
        except ValidationError as exc:
            raise ToolError("Scan returned invalid metadata or no episodes; no download submitted.") from exc
        available = {episode.ep_num for episode in scan.episodes}
        if len(available) != len(scan.episodes):
            raise ToolError("Scan returned duplicate episode numbers; no download submitted.")
        selected = set(episode_numbers) if episode_numbers is not None else available
        missing = selected - available
        if missing:
            raise ToolError(f"Requested episodes not found: {sorted(missing)}; no download submitted.")
        episodes = sorted((episode for episode in scan.episodes if episode.ep_num in selected),
                          key=lambda episode: episode.ep_num)
        unresolved = [episode.ep_num for episode in episodes if not episode.m3u8]
        if unresolved:
            raise ToolError(
                f"Selected episodes have no resolved streams: {unresolved}; no download submitted. "
                "Scan again or use download_video with a supported episode page URL."
            )
        return await download_reelshort(scan.seriesTitle, episodes, output_path)

    @mcp.tool(annotations=READ)
    async def list_tasks() -> dict[str, Any]:
        """List backend tasks, including download progress and status."""
        return {"tasks": await api.request("backend", "/api/tasks")}

    @mcp.tool(annotations=READ)
    async def get_task(task_id: PositiveID) -> dict[str, Any]:
        """Get a backend task's current status, progress, and configuration by ID."""
        return await api.request("backend", f"/api/tasks/{task_id}")

    @mcp.tool(annotations=READ)
    async def get_statistics() -> dict[str, Any]:
        """Get backend task counts and completion statistics."""
        return await api.request("backend", "/api/stats")

    return mcp


if __name__ == "__main__":
    create_server().run(transport="stdio")
