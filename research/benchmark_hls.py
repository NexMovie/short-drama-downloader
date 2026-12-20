#!/usr/bin/env python3
"""Benchmark the real backend against local HLS with simulated fragment latency.

Run: backend/.venv/bin/python research/benchmark_hls.py
Requires yt-dlp and FFmpeg on PATH. Contacts localhost only; temporary media is
removed automatically. This measures latency-bound HLS, not real CDN throughput.
"""

import argparse
import asyncio
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from services.movie.tencent_service import TencentVideoService


def probe(path):
    result = subprocess.run([
        "ffprobe", "-v", "error", "-count_packets", "-show_entries",
        "stream=codec_name,nb_read_packets:format=duration", "-of", "json", str(path),
    ], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


async def benchmark(args):
    # Use the same yt-dlp executable that the backend uses.
    os.environ["PATH"] = str(ROOT / "backend" / ".venv" / "bin") + os.pathsep + os.environ["PATH"]
    for binary in ("yt-dlp", "ffmpeg", "ffprobe"):
        if not shutil.which(binary):
            raise RuntimeError(f"Missing required executable: {binary}")
    with tempfile.TemporaryDirectory(prefix="drama-hls-benchmark-") as folder:
        root = Path(folder)
        source = root / "source"
        source.mkdir()
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=10",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "24", "-c:v", "libx264", "-preset", "ultrafast", "-g", "10",
            "-sc_threshold", "0", "-c:a", "aac", "-f", "hls", "-hls_time", "1",
            "-hls_list_size", "0", str(source / "index.m3u8"),
        ], check=True, capture_output=True)

        class Handler(SimpleHTTPRequestHandler):
            def do_GET(self):
                if self.path.split("?", 1)[0].endswith(".ts"):
                    time.sleep(args.latency_ms / 1000)
                super().do_GET()

            def log_message(self, *unused):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(source)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        samples = {str(workers): [] for workers in args.workers}
        expected = probe(source / "index.m3u8")
        try:
            for repeat in range(args.repeats):
                # Alternate order to reduce systematic warmup effects.
                workers_order = args.workers if repeat % 2 == 0 else list(reversed(args.workers))
                for workers in workers_order:
                    os.environ["DOWNLOAD_CONCURRENT_FRAGMENTS"] = str(workers)
                    output = root / f"workers-{workers}-run-{repeat}"
                    start = time.perf_counter()
                    result = await TencentVideoService().download_video(
                        f"http://127.0.0.1:{server.server_port}/index.m3u8",
                        str(output), "video.mp4", proxy="",
                    )
                    elapsed = time.perf_counter() - start
                    if not result["success"]:
                        raise RuntimeError(result.get("error", "Download failed"))
                    actual = probe(output / "video.mp4")
                    if actual["streams"] != expected["streams"]:
                        raise RuntimeError(f"Downloaded packet/codec counts differ: {actual} vs {expected}")
                    if abs(float(actual["format"]["duration"]) - float(expected["format"]["duration"])) > 0.1:
                        raise RuntimeError("Downloaded duration differs from the source")
                    samples[str(workers)].append(round(elapsed, 3))
                    print(f"workers={workers} run={repeat + 1} elapsed={elapsed:.3f}s", flush=True)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        print(json.dumps({
            "fixture": "24-second local HLS with video and audio",
            "fragment_latency_ms": args.latency_ms,
            "samples_seconds": samples,
            "median_seconds": {workers: round(statistics.median(values), 3) for workers, values in samples.items()},
            "integrity": "codec, packet count and duration match for every download",
        }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, nargs="+", choices=range(1, 33), default=[1, 8])
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--latency-ms", type=int, choices=range(0, 1001), default=80)
    asyncio.run(benchmark(parser.parse_args()))
