# Short Drama Downloader

Browse short dramas, resolve episode streams, and download videos using the
Python APIs and Vue interface in this repository.

- [Movie API](movie-api/README.md): search, catalogs, metadata, and episode streams.
- [Downloader backend](backend/README.md): downloads and background tasks.
- [MCP server](mcp-server/README.md) connects an AI client to local stdio tools for FrameXTV
  playlist resolution, [direct episode downloads](mcp-server/README.md#aiyu-episodes),
  [resumable 7Movies downloads](mcp-server/README.md#7movies),
  and SRT creation.

For MCP setup, start with the [installation and client configuration guide](mcp-server/README.md).

Once the dependencies are installed, start both local APIs with:

```sh
./run.sh
```

The script works from any directory, reuses APIs that are already running, and
checks readiness before reporting success. Keep its terminal open; Ctrl+C stops
only the APIs it started. Logs are appended to `logs/movie-api.log` and
`logs/backend.log`. Your MCP client starts the stdio MCP server automatically.

Optional `MOVIE_API_PORT` and `BACKEND_API_PORT` environment variables override
ports 8000 and 8002; update your MCP API base URLs too if you change them.
