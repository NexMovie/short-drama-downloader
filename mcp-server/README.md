# Short Drama Downloader MCP server

A local Python MCP server that connects AI clients to this repository's existing
movie API and downloader backend. It uses stdio and the
[official MCP Python SDK](https://py.sdk.modelcontextprotocol.io/).

## Install

Run from the repository root with Python 3.11 or newer:

```sh
python3 -m venv mcp-server/.venv
mcp-server/.venv/bin/python -m pip install -r mcp-server/requirements.txt
cp mcp-server/.env.example mcp-server/.env
```

On Windows, use `.venv\Scripts\python.exe` instead of `.venv/bin/python`.
The MCP environment is separate from the two API environments.

The server works with clients that support local MCP over stdio, including Codex,
Claude Desktop, Cursor, VS Code MCP, and other compatible agents. Each client must
be configured to launch it; updating this checkout does not register every agent
automatically. No AI model API key is needed.

## Start the APIs

After installing the API dependencies below, you can start both APIs from the
repository root with `./run.sh`. It checks readiness and reuses already-running
APIs. Keep the terminal open. Ctrl+C stops only the processes it started; logs
are in `logs/movie-api.log` and `logs/backend.log`.

Set up and run each API in its own terminal. These commands consistently use
`.venv` for both services:

```sh
# Terminal 1, from the repository root
cd movie-api
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```sh
# Terminal 2, from the repository root
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt yt-dlp
source .venv/bin/activate
python -m uvicorn main:app --host 127.0.0.1 --port 8002
```

Downloads require FFmpeg installed on the backend's `PATH`. The commands above
install `yt-dlp` and activate the backend environment so its executable is also
available. ReelShort batch downloads also use FFmpeg. Redis is optional; the
backend falls back to memory caching. See the [movie API guide](../movie-api/README.md)
and [backend guide](../backend/README.md) for additional configuration.
Only the movie API is needed for browsing, search, and episode stream tools.

## Configure API URLs

Edit `mcp-server/.env`, or set environment variables in your MCP client:

| Variable | Default | Purpose |
| --- | --- | --- |
| `MOVIE_API_BASE_URL` | `http://127.0.0.1:8000` | Movie API origin, without `/api/v1` |
| `BACKEND_API_BASE_URL` | `http://127.0.0.1:8002` | Downloader backend origin, without `/api` |
| `MCP_REQUEST_TIMEOUT` | `60` | API request timeout, seconds |
| `MCP_DOWNLOAD_TIMEOUT` | `600` | Single video download timeout, seconds |

The `.env` is resolved relative to `server.py`, regardless of the client's working
directory. Client environment variables override the file. On the shared Vercel
deployment, both base URLs can use the same deployment origin. Download output
then belongs to that remote backend; serverless storage and runtime limits still apply.

## Connect Codex

Run this from the repository root to register the server:

```sh
codex mcp add short-drama-downloader -- "$PWD/mcp-server/.venv/bin/python" "$PWD/mcp-server/server.py"
```

For downloads longer than a minute, add `tool_timeout_sec = 660` to the generated
`[mcp_servers.short-drama-downloader]` table in your Codex configuration.

Alternatively, copy [examples/codex.toml](examples/codex.toml) into your Codex MCP
configuration and replace `/absolute/path/to/short-drama-downloader` with this
checkout's absolute path. The example sets `tool_timeout_sec = 660` to allow
long downloads. Set a similarly long client timeout if using another client.
See [official OpenAI MCP configuration documentation](https://learn.chatgpt.com/docs/extend/mcp).

## Connect Claude Desktop or another stdio client

Merge [examples/claude-desktop.json](examples/claude-desktop.json) into your
client's MCP configuration, replacing both absolute paths. Restart or reconnect
the client after configuring it. The client launches `server.py` itself; you do
not need to run it in a third terminal. stdout carries MCP messages, and logs
go to stderr.

## Tools

| Tool | What it does |
| --- | --- |
| `list_platforms` | Supported movie provider IDs and sample URLs |
| `detect_platform` | Identify a provider from a URL |
| `list_movies` | Search titles/descriptions; filter genre/platform; paginate |
| `get_trending` | Popular dramas, optionally by platform |
| `list_genres` | Genre names and counts |
| `get_movie_content` | Metadata, episodes, stream URLs; optional fresh `episode` |
| `resolve_framextv_m3u8` | Get a verified HLS playlist URL for a FrameXTV movie |
| `get_7movies_status` | Check local progress and estimated remaining bytes offline |
| `preview_7movies` | Save the first minute only with explicit confirmation |
| `download_7movies` | Check status offline by default, or explicitly start or resume a full MP4 |
| `stop_7movies` | Stop this session's transfer and keep saved segments |
| `browse_catalog` | Provider banners and shelves by language |
| `browse_shelf` | Paginate a shelf; currently supported for ReelShort |
| `list_browse_services` | Provider names used for browsing |
| `list_languages` | Available catalog language names |
| `download_aiyu_episode` | Download one verified public episode from a matched source and save it locally |
| `download_video` | Download a video/stream URL and wait for the backend result |
| `download_videos` | Download 1–20 video/page URLs in one call, with up to 4 parallel requests |
| `create_srt` | Check original subtitles first; fall back to Whisper large-v3; return a task ID |
| `scan_reelshort` | Get a series title and episodes for batch downloading |
| `download_reelshort` | Submit selected scanned episodes as a background task |
| `download_reelshort_url` | Scan a series URL and submit selected episodes in one call; returns a task ID |
| `list_tasks` | Backend task statuses and progress |
| `get_task` | Poll one task by ID |
| `get_statistics` | Backend task statistics |

Results are structured JSON objects. List responses use `platforms`, `services`,
`languages`, or `tasks` keys; other responses retain the API's object shape.
The download tools, `stop_7movies` and `create_srt` are marked as writing tools. Other tools are read only.

### Aiyu episodes

Use `download_aiyu_episode` with a supported series URL and a one-based
episode number. The URL identifies the series. The result tells you which
provider supplied the file in `source_url`.

```json
{"url":"https://aiyushort.com/video/37724","episode":6}
```

| Aiyu ID | Hongguo ID | Media source |
| --- | --- | --- |
| 37724 | 7537619603967462425 | [ReelShort edition of 驯野](https://www.reelshort.com/zh-TW/movie/68bfd6a681d521b91500ed80), currently episodes 1–8 |
| 129903 | 7704199196974255128 | [Hongguo public MP4](https://hongguoduanju.com/player/7704199196974255128), episode 1 only |

Use `https://aiyushort.com/video/ID`, `https://hongguoduanju.com/player/ID`
or `https://hongguoduanju.com/detail?series_id=ID`. Only the listed matches
are supported. Provider editions can have different cuts, subtitles and runtimes.
For a separate public media URL use `download_video`.

The MCP host needs FFmpeg and ffprobe on its PATH. This tool runs without
the backend APIs, Chrome, a desktop or Playwright. It copies the original MP4
(`direct_mp4`) or fetches ordered HLS segments and remuxes with FFmpeg
`-c copy` (`direct_hls`). It checks audio and video duration and runs a full
decode check. Unavailable, paid, encrypted and incomplete sources fail without
creating a final file. There is no playback recording fallback.

The default destination for the example is `~/Downloads/驯野/direct/006.mp4`.
This keeps direct downloads separate from earlier recordings. Pass `output_dir`
to choose a different folder. Existing files are preserved. Reconnect your
stdio client after updating the code.

### 7Movies

These tools run on the MCP host without either API. Use Node.js 20+ and FFmpeg on
the server's PATH. For a fresh installation, install Chrome or Linux Chromium
and run `npm ci --prefix research/7movies` from the repository root. Linux
automatically checks for Chrome and then Chromium, including `/usr/bin/chromium`.
Set `SEVENMOVIES_BROWSER_PATH` in the MCP environment to select a different browser
binary. Reconnect the stdio client after updates. Restarting the movie API or
downloader service does not reload MCP. A browser crash or a blocked player
can still prevent discovery. No automatic fallback to another host occurs.

Supported unencrypted HLS formats include direct MPEG-TS playlists and 720p
fMP4 variants with one initialization file. Actual resolution depends on the
source. Use either a movie page URL or its `/watch` URL.

Call `get_7movies_status` with the watch URL. The same input to `download_7movies`
also checks the local cache without contacting the site.

```json
{"url": "https://7movies.la/movie/335797"}
```

For **one minute only**, call `preview_7movies` with the arguments below.
The downloader fetches whole segments through the 60-second mark and trims the
MP4 locally. The media budget is 24 MB per call, plus page and protocol traffic.
Check `preview_path` in `get_7movies_status` for the finished sample. The full
movie stays paused. For the **full movie**, call `download_7movies` with the
same arguments. This can use several GB. Neither tool checks the network type.

```json
{"url": "https://7movies.la/movie/335797", "confirm_download": true}
```

Keep the MCP session open. Poll `get_7movies_status` for progress, completion or
errors. Call `stop_7movies` with just the URL to pause. Closing the session also
stops its worker. Only run one session for a given movie at a time. The next
confirmed call reuses saved segments in `research/downloads/7movies/<id>/`.
If the playlist expires, include `"refresh": true` in a confirmed call. A changed
segment layout stops the transfer to avoid mixing versions. The final file goes
to `~/Downloads/7movies-<id>.mp4`. Existing files with the old `-720p.mp4`
suffix are recognized. Preview files use `-preview.mp4`.

Run `node --test research/7movies/download.test.mjs` from the repository root
to test resume and MP4 assembly with locally generated audio and video.

### Play a FrameXTV movie

Call `resolve_framextv_m3u8` with a movie watch link or its embed link.

```json
{"url": "https://framextv.cc/watch/1595124"}
```

Open the returned `m3u8_url` in VLC using **File → Open Network**. Keep the entire
URL, including its query string. If it expires, call the tool again. The tool
runs in the MCP process and contacts the player's Giant and Royal Champion
sources directly. It reads the playlist and checks that the first media segment
is reachable before returning a URL. For a master playlist it checks the first variant.

Some Giant streams use `.jpg` filenames for MPEG-TS video segments. If FFplay
reports an extension mismatch on one of these streams, use the returned URL in
this command:

```sh
ffplay -protocol_whitelist https,tls,tcp,crypto -allowed_segment_extensions jpg,ts -extension_picky 0 'M3U8_URL'
```

## Faster agent workflows

Reconnect your MCP client after updating to discover the new tools.

- For known video/stream/episode page URLs, use `download_videos` instead of
  calling `download_video` repeatedly. It runs three requests concurrently by
  default; set `concurrency` from 1 to 4. The limit applies to each call, so
  coordinate multiple agents when sharing a backend.
- For a ReelShort series URL, use `download_reelshort_url` with `episode_numbers`
  such as `[1, 2, 3]`. It scans and submits in one tool call, then returns the
  existing backend task object. Poll `get_task` with its `id`. Omit
  `episode_numbers` only when all scanned episodes are wanted. Missing episode
  numbers or selected episodes without resolved streams fail before submission.
  This uses the existing sequential ReelShort
  background worker; the improvement saves agent round trips.

Example `download_videos` arguments:

```json
{
  "videos": [
    {"url": "https://cdn.example.com/episode-1.m3u8", "filename": "episode-01.mp4"},
    {"url": "https://cdn.example.com/episode-2.m3u8", "filename": "episode-02.mp4"}
  ],
  "output_dir": "./downloads/example",
  "concurrency": 2
}
```

Batch results contain `success`, `succeeded`, `failed`, and `results` in input
order. Each item includes a one-based `index`, `url`, `filename`, `success`, and
either the backend `result` or an `error`. An individual failure does not discard
other results. Inspect item errors even when the MCP call itself succeeds.
Optional `proxy` applies to every item. Signed URLs are preserved.

Omitted filenames use a unique batch prefix and item number. Explicit batch
filenames must start with an ASCII letter/number and contain only ASCII letters,
numbers, dots, underscores, spaces, or hyphens (up to 180 characters). Directory
paths, yt-dlp templates, and case-insensitive duplicate names are rejected before
any downloads start. Choose explicit names that do not conflict with other jobs.

`download_videos` waits for the whole batch. The client timeout must cover all
waves: with 20 items, concurrency 3 and the default 600-second per-request timeout,
allow at least 4,260 seconds (`tool_timeout_sec = 4260` in Codex). The existing
660-second example covers a single download, not a full worst-case batch.
After a timeout or disconnect, some downloads may still run on the backend;
inspect the output before retrying. General video downloads have no backend task
ID. The MCP bridge does not automatically retry writes; the underlying downloader
may perform its own provider-specific retries.

Parallel downloads can reduce total elapsed time when the backend and provider
allow it; bandwidth and provider limits still determine transfer speed. These
tools use the existing downloader and do not require Jev or TypeSafe access.

The backend also downloads native HLS/DASH fragments in parallel (8 by default).
Tune `DOWNLOAD_CONCURRENT_FRAGMENTS` in the **backend** environment, then restart
the backend. This setting is separate from MCP batch `concurrency`; three parallel
videos at 8 fragment workers can use roughly 24 fragment requests. Try fewer if a
provider throttles. See [backend tuning and benchmark instructions](../backend/README.md#faster-segmented-downloads-through-the-api).

Example requests to your AI client:

- “Find five romance dramas on ReelShort.”
- “Get the episode streams for this drama URL; refresh episode 2.”
- “Download this stream into `/Users/me/Movies/dramas` as `episode-02.mp4`.”
- “Scan this ReelShort series, download episodes 1–3, and check the task status.”
- “Create Chinese SRT for this URL, reusing the video I already downloaded, and show any uncertain lines.”

`download_video` accepts `url` (either a direct stream URL or an episode web `page_url` such as Tencent Video `https://v.qq.com/x/cover/.../....html`), `output_dir`, optional `filename`, and optional
HTTP(S) `proxy`. Its result reports the backend output directory, not a local
file transfer. `download_reelshort` accepts `series_title`, `episodes`, and
`output_path`; each episode has `ep_num`, `title`, `url`, optional `m3u8`, and
optional `thumbnail`. Pass the selected episode objects returned by `scan_reelshort`.

Relative output paths use the backend's working directory. Stream URLs may expire;
resolve them again when necessary. A null stream URL means the provider has not
supplied a direct public stream or requires local backend extraction via yt-dlp using
the episode's `page_url` (e.g. on Tencent Video). Provider failures and task status reflect
the existing backend behavior. The bridge does not bypass paid access or DRM.

Connection failures, invalid inputs, API errors, and unsuccessful downloads are
returned as MCP tool errors. Requests are not automatically retried. If a download
times out or disconnects, it may still be running on the backend; check before
submitting it again. Background task polling applies to `download_reelshort` and `create_srt`;
`download_video` uses the backend's synchronous endpoint and has no task ID.

## Create SRT subtitles

Install the optional dependencies in the **backend** environment and restart the
backend. Reconnect the MCP server/client after updating to discover `create_srt`.

```sh
backend/.venv/bin/python -m pip install -r backend/requirements-subtitles.txt
```

FFmpeg and ffprobe must be on the backend's PATH. SRT jobs require a local,
long-lived backend; they are disabled on Vercel. The MCP process itself does not
need Whisper installed. First transcription may download large-v3 model weights,
and CPU processing can take several minutes. Original-subtitle jobs never load
the model. The dependency file pins PyAV to a version compatible with faster-whisper.

`create_srt` accepts:

| Argument | Default | Meaning |
| --- | --- | --- |
| `url` | Required | Original HTTP(S) video page/stream URL to inspect |
| `output_dir` | `./downloads/subtitles` | Backend output folder; each job gets a unique subfolder |
| `language` | Automatic | Language code, e.g. `zh` or `en`; preserves the spoken language |
| `video_path` | Download if needed | Existing video on the backend machine; the URL is still checked first |
| `initial_prompt` | None | Names/vocabulary to help Whisper, not translation instructions |
| `original_only` | `false` | Fail when no original track matches, rather than transcribing |

The order is: inspect the source with yt-dlp, download/convert a matching original
track, check embedded text subtitles if needed, then use Whisper only when no
matching original exists. Provider automatic captions are recorded separately
and are never labeled original. A failed source check or original download stops
the job. With multiple original languages and no clear source language, specify
`language`. Source detection is limited to tracks the provider exposes to yt-dlp;
burned-in captions are pixels and are not SRT files.
ISO language aliases (such as `spa`/`es`) are matched. Live-chat metadata is not
treated as subtitles. Full embedded tracks take priority over forced tracks;
forced-only output is marked for review because it may omit dialogue. An
unlabeled original track blocks fallback when its language cannot be verified.

Poll `get_task` using the returned `id`. `status` is `Pending`, `Running`,
`Completed`, or `Failed`. Read `config.stage` for the processing step.
On completion, `config.result` contains `srt_path`, `review_path`, `origin`
(`original`, `embedded`, or `whisper`), `language`, `cue_count`, `source_check`,
`requires_review` and `review_count`. On failure, read `config.error`.
Paths refer to the backend machine. No existing SRT is overwritten.
Jobs run in process; a backend restart interrupts work and a stale task must be
checked before resubmitting.

Whisper uses multilingual large-v3, beam search, voice activity detection and word
timestamps. The SRT preserves uncertain speech; the accompanying `review.json`
flags low-confidence words/segments, possible repetition and long cues. All
Whisper output has `requires_review: true`, including when no individual line is
flagged. Scores are diagnostics, not measured accuracy percentages. Verify names,
numbers and difficult dialogue against the audio before publishing. No tool can
guarantee every word is correct. See the
[faster-whisper documentation](https://github.com/SYSTRAN/faster-whisper) and
[Whisper model limitations](https://huggingface.co/openai/whisper-large-v3).

## Verify

From the repository root:

```sh
cd mcp-server
.venv/bin/python -m unittest discover -s tests -v
```

The tests cover routing to both APIs, input validation, signed URL preservation,
download/task request shapes, error propagation, and a real subprocess MCP stdio
handshake and tool calls. They do not download media or require provider access.
