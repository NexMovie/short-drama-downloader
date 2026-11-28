"""Local stdio MCP server for Short Drama Downloader."""

from contextlib import asynccontextmanager
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import AfterValidator, BaseModel, Field, HttpUrl

from api_client import DramaAPI, Settings
from framextv import resolve_movie_playlist


def validate_url(value: str) -> str:
    HttpUrl(value)
    return value  # Preserve signed stream URLs exactly as provided.


WebURL = Annotated[str, AfterValidator(validate_url), Field(description="Absolute HTTP or HTTPS URL")]
Page = Annotated[int, Field(ge=1)]
Limit = Annotated[int, Field(ge=1, le=100)]
PositiveID = Annotated[int, Field(ge=1)]


class ReelShortEpisode(BaseModel):
    ep_num: PositiveID
    title: str
    url: WebURL
    m3u8: WebURL | None = None
    thumbnail: WebURL | None = None


READ = ToolAnnotations(read_only_hint=True, open_world_hint=True)
WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True,
)


def create_server(api: DramaAPI | None = None) -> MCPServer:
    api = api if api is not None else DramaAPI(Settings.from_env())

    @asynccontextmanager
    async def lifespan(server):
        async with api:
            yield

    mcp = MCPServer(
        "short-drama-downloader",
        instructions=(
            "Browse short dramas, resolve public episode streams, and download using the existing APIs. "
            "Use list_platforms and list_browse_services to discover providers. "
            "Download paths refer to the backend machine. Streams can expire or be unavailable. "
            "For ReelShort batch downloads, scan_reelshort returns episodes for download_reelshort; "
            "poll get_task using the returned task ID. "
            "create_srt checks original subtitles before Whisper and returns a task ID; "
            "poll get_task for SRT paths, provenance, and uncertainty review results."
        ),
        lifespan=lifespan,
    )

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
