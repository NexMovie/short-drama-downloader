#!/usr/bin/env python3
"""Run python3 download.py to save the movie beside this file.
Requires Python 3.9+ and FFmpeg (including ffprobe). No pip packages needed.
Rerun to resume. If the link expires, use python3 download.py --url 'NEW_URL'.
"""
import argparse
import concurrent.futures as futures
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

LINK_FILE = Path(__file__).resolve().with_name("M3U8-Link.txt")
OUTPUT = Path(__file__).resolve().with_name("Avengers-Doomsday-2026.mp4")
SOURCE = re.compile(r"https://e1\.saltmeadow\.link/proxy\?u=[a-zA-Z0-9_=.-]+")


def executable(name):
    path = shutil.which(name)
    if path:
        return path
    for folder in ("/opt/homebrew/opt/ffmpeg@6/bin", "/opt/homebrew/bin", "/usr/local/bin"):
        path = Path(folder) / name
        if os.access(path, os.X_OK):
            return str(path)
    raise RuntimeError(f"{name} not found. Install FFmpeg with 'brew install ffmpeg'.")


def fetch(url, limit):
    if not SOURCE.fullmatch(url):
        raise RuntimeError("Expected a playlist or segment from the original stream host.")
    with urlopen(url, timeout=30) as response:
        data = response.read(limit + 1)
        size = response.headers.get("Content-Length")
        if not data or len(data) > limit or (size and int(size) != len(data)):
            raise ValueError("Incomplete or oversized response")
        return data


def playlist(url):
    lines = fetch(url, 4_000_000).decode("utf-8-sig").strip().splitlines()
    if not lines or lines[0] != "#EXTM3U" or lines[-1] != "#EXT-X-ENDLIST":
        raise RuntimeError("This link did not return a complete movie playlist.")
    durations, urls = [], []
    for line in lines:
        if line.startswith("#EXTINF:"):
            durations.append(float(line.split(":")[1].split(",")[0]))
        elif line.startswith(("#EXT-X-KEY", "#EXT-X-DISCONTINUITY", "#EXT-X-BYTERANGE")):
            raise RuntimeError("Unsupported playlist format.")
        elif line and not line.startswith("#"):
            if not SOURCE.fullmatch(line):
                raise RuntimeError("Unexpected video segment address.")
            urls.append(line)
    if not urls or len(urls) != len(durations):
        raise RuntimeError("Missing video segments.")
    return durations, urls


def video_packets(data):
    # The service packages MPEG-TS packets inside an image container.
    start = next((i for i in range(min(4096, len(data)))
                  if data[i:i+188*6:188] == b"G" * 6), None)
    if start is None:
        raise ValueError("No MPEG-TS video packets in the response")
    end = len(data) - (len(data) - start) % 188
    if data[start:end:188].count(0x47) != (end - start) // 188:
        raise ValueError("Damaged MPEG-TS segment")
    if data.startswith(b"\x89PNG") and not data.endswith(b"IEND\xaeB`\x82"):
        raise ValueError("Truncated image container")
    return memoryview(data)[start:end]


def save_segment(url, path):
    if path.exists() and path.stat().st_size > 0 and path.stat().st_size % 188 == 0:
        return
    for attempt in range(5):
        try:
            data = video_packets(fetch(url, 40_000_000))
            break
        except (OSError, ValueError) as exc:
            if isinstance(exc, HTTPError) and exc.code in (401, 403, 410):
                raise
            if attempt == 4:
                raise RuntimeError(f"Failed to fetch segment {path.stem}. Rerun to resume.") from exc
            time.sleep(2 ** attempt)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def download(urls, files):
    pool = futures.ThreadPoolExecutor(max_workers=8)
    try:
        jobs = [pool.submit(save_segment, url, path) for url, path in zip(urls, files)]
        for n, job in enumerate(futures.as_completed(jobs), 1):
            job.result()
            if n == 1 or n % 10 == 0 or n == len(files):
                print(f"\rDownloading  {n}/{len(files)}  {n/len(files):.1%}", end="", flush=True)
        print()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def merge(files, target, seconds, ffmpeg, ffprobe):
    if shutil.disk_usage(target.parent).free < sum(f.stat().st_size for f in files) + 100_000_000:
        raise RuntimeError("Free more disk space for the MP4, then rerun to resume.")
    print("Saving MP4 without re-encoding…", flush=True)
    cmd = [ffmpeg, "-nostdin", "-v", "fatal", "-y", "-f", "mpegts", "-i", "pipe:0",
           "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-bsf:a", "aac_adtstoasc",
           "-movflags", "+faststart", str(target)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            with proc.stdin:
                for path in files:
                    with path.open("rb") as part:
                        shutil.copyfileobj(part, proc.stdin, 1024 * 1024)
        except BaseException:
            proc.kill()
            raise
        if proc.wait():
            raise RuntimeError("FFmpeg could not finish the MP4. Segments were kept.")
    info = subprocess.check_output([ffprobe, "-v", "error", "-show_entries",
                                    "stream=codec_type,duration", "-of", "json", str(target)])
    tracks = {s["codec_type"]: float(s.get("duration", 0)) for s in json.loads(info)["streams"]}
    if any(abs(tracks.get(kind, 0) - seconds) > 1 for kind in ("video", "audio")):
        raise RuntimeError("MP4 duration check failed. Downloaded segments were kept.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Playlist URL (defaults to M3U8-Link.txt beside this script)")
    parser.add_argument("--sample", action="store_true", help="Save only the first two segments as a test")
    args = parser.parse_args()
    out = OUTPUT.with_suffix(".sample.mp4") if args.sample else OUTPUT
    if out.exists():
        print(f"Already saved: {out}")
        return
    ffmpeg, ffprobe = executable("ffmpeg"), executable("ffprobe")
    print("Checking the playlist…", flush=True)
    url = args.url
    if not url and LINK_FILE.is_file():
        url = LINK_FILE.read_text().strip()
    if not url:
        parser.error("Supply --url or save the playlist URL in M3U8-Link.txt beside download.py.")
    durations, urls = playlist(url)
    if args.sample:
        durations, urls = durations[:2], urls[:2]
    # Use the timing sequence so refreshed URLs can reuse completed segments.
    key = hashlib.sha256(str(durations).encode()).hexdigest()[:16]
    cache = out.parent / f".{out.stem}-{key}.parts"
    cache.mkdir(mode=0o700, exist_ok=True)
    files = [cache / f"{i:05}.ts" for i in range(1, len(urls) + 1)]
    download(urls, files)
    partial = cache / "movie.mp4"
    merge(files, partial, sum(durations), ffmpeg, ffprobe)
    partial.replace(out)
    print(f"Saved: {out}")
    for part in files:
        part.unlink(missing_ok=True)
    if not any(cache.iterdir()):
        cache.rmdir()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nPaused. Run the same command to resume.")
    except HTTPError as exc:
        sys.exit(f"\nHTTP {exc.code}. If the link expired, rerun with --url 'NEW_URL'.")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"\n{exc}")
