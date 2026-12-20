# Download transfer optimization

Goal: reduce transfer time for segmented video without changing selected quality.
Keep existing MCP changes in the working tree intact.

The API delegates general downloads to `TencentVideoService.download_video`, which
currently leaves yt-dlp at its default of one concurrent HLS/DASH fragment. The
chosen approach is to use yt-dlp's native fragment concurrency rather than add an
external downloader, new model service, or parallel byte-range implementation.

- [x] Inspect the active backend download path and official yt-dlp options.
- [x] Add a reproducible local HLS benchmark with simulated per-fragment delay,
  repeated cold output downloads, codec/packet/duration checks, and alternating
  measurement order. Record the unmodified baseline.
- [x] Add failing backend command-boundary tests for default concurrency 8,
  `DOWNLOAD_CONCURRENT_FRAGMENTS` overrides (1–32), invalid-value fallback,
  unchanged quality selection, exact URL/proxy preservation and errors.
- [x] Add the bounded setting to the existing backend yt-dlp invocation; the same
  command is reused on the existing provider-specific retry path.
- [x] Repeat the benchmark and retain the change only with measured improvement.
- [x] Document configuration, interaction with batch concurrency, applicability,
  restart requirements and measured limitations. Run backend, catalog and MCP
  suites and inspect the diff.

Scope: the shared API download path used by MCP and frontend; ReelShort's separate
FFmpeg batch worker and standalone research CLIs keep their existing behavior.
No quality reduction or transfer-time guarantee. Native HLS/DASH only; direct
MP4 downloads and extraction latency do not benefit from fragment concurrency.

Results: controlled HLS median 2.941 s → 0.923 s (3.19×); live Tencent
two-run median 140.452 s → 25.012 s (5.62×). All 62 tests pass; see
`docs/performance/2026-11-10-downloads.md` for samples and limitations.
