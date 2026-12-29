"""Local single-episode playback recording for the Aiyu web player."""

import asyncio
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from mcp.server.mcpserver.exceptions import ToolError
from playwright.async_api import Error as BrowserError, async_playwright

# Cross-reference verified against the original title and season.
SERIES = {
    "7537619603967462425": ("37724", "驯野"),
    "7704199196974255128": ("129903", "姐妹话事人：我的婆婆我罩着"),
}


def resolve_series(url: str) -> tuple[str, str | None]:
    if match := re.fullmatch(r"https://aiyushort\.com/video/([0-9]{1,15})/?", url):
        return f"https://aiyushort.com/video/{match[1]}", None
    match = re.fullmatch(r"https://hongguoduanju\.com/(?:player/|detail\?series_id=)([0-9]+)/?", url)
    if not match or match[1] not in SERIES:
        raise ToolError("No verified match. Supply the exact https://aiyushort.com/video/NUMBER URL.")
    key, title = SERIES[match[1]]
    return f"https://aiyushort.com/video/{key}", title


async def record(url: str, expected: str | None, episode: int, recording: Path) -> tuple[str, float]:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome", headless=False)
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            title = (await page.locator("h1").first.inner_text()).strip()
            if expected and title != expected:
                raise ToolError("The alternate listing no longer matches the requested series.")
            ranges = page.locator('button[x-text="range.label"]:visible')
            await page.locator('button:visible span[x-text*="episode.no"]').first.wait_for()
            for button in await ranges.all():
                bounds = re.fullmatch(r"(\d+)\s*-\s*(\d+)", (await button.inner_text()).strip())
                if bounds and int(bounds[1]) <= episode <= int(bounds[2]):
                    await button.click()
                    break
            choice = page.locator('button:visible span[x-text*="episode.no"]').filter(
                has_text=re.compile(rf"^(?:第)?{episode}(?:集)?$")
            )
            video = page.locator("video").first
            previous = await video.evaluate("v => v.currentSrc")
            if episode != 1:
                await choice.first.click(timeout=8000)
            await page.wait_for_function("""([episode, previous]) => {
                const v = document.querySelector('video');
                return document.body.innerText.split(/\\s+/).includes('第' + episode + '集')
                    && v && v.readyState >= 2 && v.currentSrc
                    && (episode === 1 || v.currentSrc !== previous);
            }""", arg=[episode, previous], timeout=45000)
            # Wait for actual playback so a pending source swap has settled.
            await video.evaluate("v => v.play()")
            await page.wait_for_function("""() => {
                const v = document.querySelector('video');
                return v && v.readyState >= 3 && v.currentTime > 1;
            }""", timeout=20000)
            duration = await video.evaluate("v => v.duration")
            script = Path(__file__).with_name("record_episode.js").read_text(encoding="utf-8")

            async def keep_episode(route):
                if route.request.is_navigation_request():
                    await route.abort()
                else:
                    await route.continue_()

            await page.route("**/*", keep_episode)
            async with page.expect_download(timeout=510000) as event:
                await video.evaluate(script)
            await (await event.value).save_as(recording)
            return title, duration
        finally:
            await browser.close()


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


async def encode(recording: Path, output: Path, duration: float) -> dict:
    await run_media(
        "ffmpeg", "-v", "error", "-xerror", "-i", str(recording), "-map", "0:v:0",
        "-map", "0:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
        "-pix_fmt", "yuv420p", "-fps_mode", "vfr", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(output),
    )
    data = json.loads(await run_media(
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration",
        "-of", "json", str(output),
    ))
    streams = {s["codec_type"]: s for s in data["streams"]}
    for kind in ("video", "audio"):
        length = float(streams.get(kind, {}).get("duration", 0))
        if not duration - 0.35 <= length <= duration + 0.5:
            raise ToolError(f"Incomplete {kind}: got {length:.2f}s, expected {duration:.2f}s.")
    await run_media("ffmpeg", "-v", "error", "-xerror", "-i", str(output),
                    "-map", "0:v", "-map", "0:a", "-f", "null", "-")
    video = streams["video"]
    return {"duration_seconds": float(video["duration"]), "width": video["width"],
            "height": video["height"], "bytes": output.stat().st_size}


async def download_episode(url: str, episode: int, output_dir: str | None = None) -> dict:
    source, expected = resolve_series(url)
    folder = Path(output_dir).expanduser() if output_dir else (
        Path.home() / "Downloads" / (expected or f"Aiyu-{source.rsplit('/', 1)[1]}")
    )
    destination = folder.absolute() / f"{episode:03d}.mp4"
    if destination.exists():
        raise ToolError(f"File already exists: {destination}. Choose another output_dir.")
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        raise ToolError("Install ffmpeg and ffprobe on the MCP server PATH.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        async with asyncio.timeout(600):
            with TemporaryDirectory(dir=folder) as tmp:
                recording = Path(tmp) / "episode.webm"
                output = Path(tmp) / "episode.mp4"
                title, duration = await record(source, expected, episode, recording)
                info = await encode(recording, output, duration)
                # Publish only after validation, without replacing any concurrent writer.
                os.link(output, destination)
    except BrowserError as exc:
        raise ToolError(f"Chrome playback failed for episode {episode}: {str(exc)[:320]}") from exc
    except TimeoutError as exc:
        raise ToolError("Episode recording timed out. Check playback in Chrome.") from exc
    except OSError as exc:
        raise ToolError(f"Cannot save episode: {exc}") from exc
    return {"title": title, "episode": episode, "source_url": source, "output_path": str(destination),
            "method": "browser_playback_recording", **info}
