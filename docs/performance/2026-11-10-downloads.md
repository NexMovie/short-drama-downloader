# Segmented download performance

The shared backend delegated video transfers to yt-dlp without specifying native
HLS/DASH fragment concurrency. Its default was one fragment at a time. Added
`--concurrent-fragments 8`, configurable with `DOWNLOAD_CONCURRENT_FRAGMENTS`
(1–32). Format selection and remux settings are unchanged. No new dependencies.

## Controlled measurement

Command: `backend/.venv/bin/python research/benchmark_hls.py`

Fixture: local 24-second H.264/AAC HLS, with 80 ms delay per transport-stream
request. Downloads use unique temporary output paths; the order alternates across
three runs. Every output matches the fixture's codec, packet counts and duration.
Installed yt-dlp version: 2026.10.26. These are wall-clock measurements including
extraction and postprocessing, rather than estimates from transfer speed.

| Configuration | Run 1 | Run 2 | Run 3 | Median |
| --- | ---: | ---: | ---: | ---: |
| Original backend | 2.774 s | 2.887 s | 2.932 s | 2.887 s |
| Updated backend, workers=1 | 2.953 s | 2.924 s | 2.941 s | 2.941 s |
| Updated backend, workers=8 | 0.943 s | 0.903 s | 0.923 s | 0.923 s |

Within the same updated-code run, eight workers were 3.19× faster than one, a
68.6% reduction in elapsed time. The difference is much larger than the observed
run-to-run variation. The original backend ignored the new environment variable;
its extra workers=8-labelled baseline samples remained serial (median 2.904 s).

## Live Tencent comparison

Downloaded the previously supplied episode
`https://v.qq.com/x/cover/mzc00200pf3fkpw/c00460kchvk.html` through the same
`TencentVideoService.download_video` path, with fresh temporary output files for
each run. Tested the order 1, 8, 8, 1 fragment workers to reduce order bias.

| Fragment workers | First sample | Second sample | Median |
| --- | ---: | ---: | ---: |
| 1 | 175.170 s | 105.734 s | 140.452 s |
| 8 | 24.484 s | 25.539 s | 25.012 s |

The two-run median improved by 5.62× (82.2% less elapsed time). Even the slowest
parallel sample was over four times faster than the fastest serial sample.
The serial results show substantial network variability; these four observations
are evidence for this video and connection, not a general provider speed promise.

Every download reported the same 1280×720 HEVC video, AAC audio, 587.691-second
duration, 14,689 video packets, 13,774 audio packets, and 34,276,524-byte file size.
All four temporary downloads were removed after measuring; the user's original
download was preserved. Restarted the idle local backend to activate the setting.

Verification: 37 backend tests, 5 catalog API tests and 20 MCP tests passed.
The existing movie API suite reports an httpx/Starlette deprecation warning.

## Limits

This fixture isolates request latency and demonstrates a benefit for segmented
transfers; it does not establish a universal real-world speedup. A saturated
connection, provider throttling, direct MP4 transfer, or slow extraction can limit
the benefit. Concurrent videos multiply fragment connections. Use 1 for the old
serial behavior, or lower values when a provider throttles. Existing standalone
research download scripts and ReelShort's separate FFmpeg worker are unchanged.
