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

## Start the APIs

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
| `browse_catalog` | Provider banners and shelves by language |
| `browse_shelf` | Paginate a shelf; currently supported for ReelShort |
| `list_browse_services` | Provider names used for browsing |
| `list_languages` | Available catalog language names |
| `download_video` | Download a video/stream URL and wait for the backend result |
| `scan_reelshort` | Get a series title and episodes for batch downloading |
| `download_reelshort` | Submit selected scanned episodes as a background task |
| `list_tasks` | Backend task statuses and progress |
| `get_task` | Poll one task by ID |
| `get_statistics` | Backend task statistics |

Results are structured JSON objects. List responses use `platforms`, `services`,
`languages`, or `tasks` keys; other responses retain the API's object shape.
The two download tools are marked as writing tools. Other tools are read only.

Example requests to your AI client:

- “Find five romance dramas on ReelShort.”
- “Get the episode streams for this drama URL; refresh episode 2.”
- “Download this stream into `/Users/me/Movies/dramas` as `episode-02.mp4`.”
- “Scan this ReelShort series, download episodes 1–3, and check the task status.”

`download_video` accepts `url`, `output_dir`, optional `filename`, and optional
HTTP(S) `proxy`. Its result reports the backend output directory, not a local
file transfer. `download_reelshort` accepts `series_title`, `episodes`, and
`output_path`; each episode has `ep_num`, `title`, `url`, optional `m3u8`, and
optional `thumbnail`. Pass the selected episode objects returned by `scan_reelshort`.

Relative output paths use the backend's working directory. Stream URLs may expire;
resolve them again when necessary. A null stream URL means the provider has not
supplied a public stream. Provider failures and task status reflect the existing
backend behavior. The bridge does not bypass paid access or DRM.

Connection failures, invalid inputs, API errors, and unsuccessful downloads are
returned as MCP tool errors. Requests are not automatically retried. If a download
times out or disconnects, it may still be running on the backend; check before
submitting it again. Background task polling applies to `download_reelshort`;
`download_video` uses the backend's synchronous endpoint and has no task ID.

## Verify

From the repository root:

```sh
cd mcp-server
.venv/bin/python -m unittest discover -s tests -v
```

The tests cover routing to both APIs, input validation, signed URL preservation,
download/task request shapes, error propagation, and a real subprocess MCP stdio
handshake and tool calls. They do not download media or require provider access.
