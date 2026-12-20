#!/usr/bin/env bash
# Start the local APIs required by the MCP server. Compatible with macOS Bash 3.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CATALOG_PORT="${MOVIE_API_PORT:-8000}"
BACKEND_PORT="${BACKEND_API_PORT:-8002}"
CATALOG_PID=""
BACKEND_PID=""
export PATH="$ROOT/backend/.venv/bin:$PATH"

fail() {
    echo "Error: $*" >&2
    exit 1
}

for port in "$CATALOG_PORT" "$BACKEND_PORT"; do
    [[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] && (( port <= 65535 )) || fail "Ports must be integers from 1 to 65535."
done
[[ "$CATALOG_PORT" != "$BACKEND_PORT" ]] || fail "The APIs need different ports."
command -v curl >/dev/null || fail "curl is required for readiness checks."
mkdir -p "$ROOT/logs"

cleanup() {
    trap - EXIT INT TERM
    for pid in "$CATALOG_PID" "$BACKEND_PID"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
        fi
    done
    for pid in "$CATALOG_PID" "$BACKEND_PID"; do
        if [[ -n "$pid" ]]; then
            wait "$pid" 2>/dev/null || true
        fi
    done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ready() {
    curl --noproxy '*' --fail --silent --output /dev/null --max-time 2 "$1"
}

start_api() {
    local name="$1" directory="$2" module="$3" port="$4" route="$5"
    local url="http://127.0.0.1:$port$route"
    local logfile="$ROOT/logs/$directory.log"
    local pid attempt
    if ready "$url"; then
        echo "$name already running at http://127.0.0.1:$port"
        return
    fi
    [[ -x "$ROOT/$directory/.venv/bin/python" ]] || fail "Missing $directory/.venv. Follow mcp-server/README.md to install dependencies."
    if [[ "$directory" == backend ]]; then
        command -v yt-dlp >/dev/null || fail "Install yt-dlp in backend/.venv before starting."
        command -v ffmpeg >/dev/null || fail "Install FFmpeg and add it to PATH before starting."
    fi
    echo "Starting $name at http://127.0.0.1:$port (log: $logfile)"
    (
        cd "$ROOT/$directory"
        exec "$ROOT/$directory/.venv/bin/python" -m uvicorn "$module" --host 127.0.0.1 --port "$port"
    ) >>"$logfile" 2>&1 &
    pid=$!
    if [[ "$directory" == movie-api ]]; then
        CATALOG_PID="$pid"
    else
        BACKEND_PID="$pid"
    fi
    for (( attempt=0; attempt<30; attempt++ )); do
        if ! kill -0 "$pid" 2>/dev/null; then
            tail -n 20 "$logfile" >&2
            fail "$name exited during startup. See $logfile"
        fi
        if ready "$url"; then
            echo "$name ready."
            return
        fi
        sleep 1
    done
    tail -n 20 "$logfile" >&2
    fail "$name was not ready in time. See $logfile"
}

start_api "Catalog API" movie-api app.main:app "$CATALOG_PORT" /api/v1/movie/supported-platforms
start_api "Downloader backend" backend main:app "$BACKEND_PORT" /api/tasks

echo "Both APIs are ready. Your MCP client launches mcp-server/server.py automatically."
if [[ -z "$CATALOG_PID" && -z "$BACKEND_PID" ]]; then
    exit 0
fi
echo "Keep this terminal open. Ctrl+C stops only the APIs started by this script."
while true; do
    for pid in "$CATALOG_PID" "$BACKEND_PID"; do
        if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then
            fail "An API stopped unexpectedly. Check the files in $ROOT/logs."
        fi
    done
    sleep 2
done
