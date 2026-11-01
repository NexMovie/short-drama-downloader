"""HTTP bridge to the existing catalog and downloader services."""

from dataclasses import dataclass
import math
import os
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv
import httpx
from mcp.server.mcpserver.exceptions import ToolError


@dataclass(frozen=True)
class Settings:
    movie_api_base_url: str = "http://127.0.0.1:8000"
    backend_api_base_url: str = "http://127.0.0.1:8002"
    request_timeout: float = 60
    download_timeout: float = 600

    def __post_init__(self):
        for name in ("movie_api_base_url", "backend_api_base_url"):
            url = urlsplit(getattr(self, name))
            if url.scheme not in {"http", "https"} or not url.hostname or url.query or url.fragment:
                raise ValueError(f"{name} must be an HTTP(S) base URL without a query or fragment")
        for name in ("request_timeout", "download_timeout"):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number of seconds")

    @classmethod
    def from_env(cls):
        # MCP clients often launch from a different directory.
        load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)
        return cls(
            movie_api_base_url=os.getenv("MOVIE_API_BASE_URL", cls.movie_api_base_url),
            backend_api_base_url=os.getenv("BACKEND_API_BASE_URL", cls.backend_api_base_url),
            request_timeout=float(os.getenv("MCP_REQUEST_TIMEOUT", "60")),
            download_timeout=float(os.getenv("MCP_DOWNLOAD_TIMEOUT", "600")),
        )


class DramaAPI:
    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.client = httpx.AsyncClient(timeout=settings.request_timeout, transport=transport)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.aclose()

    async def aclose(self):
        await self.client.aclose()

    async def request(
        self,
        service: Literal["movie", "backend"],
        path: str,
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        download: bool = False,
    ) -> Any:
        base_url = self.settings.movie_api_base_url if service == "movie" else self.settings.backend_api_base_url
        env_name = "MOVIE_API_BASE_URL" if service == "movie" else "BACKEND_API_BASE_URL"
        timeout = self.settings.download_timeout if download else self.settings.request_timeout
        try:
            response = await self.client.request(
                method, f"{base_url.rstrip('/')}/{path.lstrip('/')}",
                params={key: value for key, value in (params or {}).items() if value is not None},
                json=body, timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            raise ToolError(
                f"{service} API timed out after {timeout:g}s. Check {env_name}. "
                "A download may still be running on the backend; check before retrying."
                if download else f"{service} API timed out after {timeout:g}s. Check {env_name}."
            ) from exc
        except httpx.RequestError as exc:
            raise ToolError(f"Cannot reach the {service} API. Start the service or check {env_name}.") from exc

        if not response.is_success:
            detail = ""
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    detail = str(payload.get("detail", ""))[:500]
            except ValueError:
                pass
            raise ToolError(f"{service} API returned HTTP {response.status_code} for {path}. {detail}".rstrip())
        try:
            payload = response.json()
        except ValueError as exc:
            raise ToolError(f"{service} API returned invalid JSON for {path}. Check {env_name} points to the API.") from exc
        if not isinstance(payload, (dict, list)):
            raise ToolError(f"{service} API returned an unexpected JSON response for {path}.")
        return payload
