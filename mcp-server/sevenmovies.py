"""Control local 7Movies downloads without holding a long-running MCP call open."""

import asyncio
import json
import os
from pathlib import Path
import signal
import subprocess

from mcp.server.mcpserver.exceptions import ToolError

SCRIPT = Path(__file__).resolve().parents[1] / "research" / "7movies" / "download.mjs"


def _watch_url(url: str) -> str:
    return url.rstrip("/").removesuffix("/watch") + "/watch"


def _status(url: str) -> dict:
    try:
        result = subprocess.run(
            ["node", str(SCRIPT), url, "--json"], capture_output=True, text=True, timeout=10,
        )
    except FileNotFoundError as exc:
        raise ToolError("7Movies needs Node.js 20+ on the MCP server PATH.") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError("Could not launch the offline 7Movies status check.") from exc
    if result.returncode:
        raise ToolError(result.stderr.strip()[:500] or "7Movies status check failed.")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ToolError("Invalid 7Movies status response.") from exc


class SevenMovies:
    """Each stdio server owns its workers and stops them when its client exits."""

    def __init__(self):
        self.jobs: dict[str, asyncio.subprocess.Process] = {}
        self.errors: dict[str, str] = {}
        self.lock = asyncio.Lock()

    async def status(self, url: str) -> dict:
        result = await asyncio.to_thread(_status, url)
        key = _watch_url(url)
        async with self.lock:
            process = self.jobs.get(key)
            if process is not None and process.returncode is not None:
                _, stderr = await process.communicate()
                del self.jobs[key]
                if process.returncode:
                    self.errors[key] = stderr.decode(errors="replace").strip()[-500:] or "Download failed."
            if key in self.jobs:
                result["state"] = "running"
            elif result["state"] != "complete" and key in self.errors:
                result.update(state="failed", error=self.errors[key])
        return result

    async def download(self, url: str, *, confirm_download: bool, refresh: bool, preview: bool = False) -> dict:
        result = await self.status(url)
        if not confirm_download or result["state"] in {"running", "complete"} or (preview and result.get("preview_path")):
            return {**result, "started": False}
        key = _watch_url(url)
        async with self.lock:
            if key in self.jobs:
                return {**result, "state": "running", "started": False}
            args = ["node", str(SCRIPT), key, "--preview" if preview else "--download"]
            if refresh:
                args.append("--refresh")
            try:
                self.jobs[key] = await asyncio.create_subprocess_exec(
                    *args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    start_new_session=os.name == "posix",
                )
            except OSError as exc:
                raise ToolError(f"Cannot launch 7Movies downloader: {exc}") from exc
            self.errors.pop(key, None)
        return {**result, "state": "running", "started": True}

    async def stop(self, url: str) -> dict:
        key = _watch_url(url)
        async with self.lock:
            process = self.jobs.get(key)
            if not process or process.returncode is not None:
                return {"stopped": False}
            try:
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGTERM)
                else:
                    process.terminate()
                try:
                    await asyncio.wait_for(process.communicate(), timeout=5)
                except asyncio.TimeoutError:
                    if os.name == "posix":
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                    await process.communicate()
            except ProcessLookupError:
                await process.wait()
            del self.jobs[key]
            return {"stopped": True}

    async def close(self):
        await asyncio.gather(*(self.stop(key) for key in list(self.jobs)))
