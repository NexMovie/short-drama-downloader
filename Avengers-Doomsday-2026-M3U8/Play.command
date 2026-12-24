#!/opt/homebrew/bin/python3
"""Play the saved HLS stream locally. No video files are written to disk."""
import re
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

SOURCE = Path(__file__).with_name("M3U8-Link.txt")
FF = Path("/opt/homebrew/opt/ffmpeg@6/bin")
PREFIX = "/" + secrets.token_hex(16) + "/"
VALID_URL = re.compile(r"https://e1\.saltmeadow\.link/proxy\?u=[A-Za-z0-9_=%.-]+")


def fetch(url, limit):
    if not VALID_URL.fullmatch(url):
        raise ValueError("Unexpected stream address.")
    with requests.get(url, timeout=(8, 22), stream=True, allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError(f"HTTP {r.status_code}. The saved stream may have expired.")
        data = bytearray()
        for block in r.iter_content(128 * 1024):
            data.extend(block)
            if len(data) > limit:
                raise ValueError("Response too large.")
        return data


def playlist():
    lines = fetch(SOURCE.read_text().strip(), 4000000).decode("utf-8-sig").splitlines()
    if not lines or lines[0] != "#EXTM3U":
        raise ValueError("The server did not return a playlist.")
    urls = []
    out = []
    for line in lines:
        if not line:
            continue
        if VALID_URL.fullmatch(line):
            out.append(f"{len(urls)}.ts")
            urls.append(line)
        elif line in ("#EXTM3U", "#EXT-X-ENDLIST") or re.fullmatch(
            r"#EXT(?:INF|-X-(?:VERSION|TARGETDURATION|MEDIA-SEQUENCE)):[0-9.,]+", line
        ):
            out.append(line)
        else:
            raise ValueError("The playlist format has changed.")
    if not urls:
        raise ValueError("No video segments found.")
    return ("\n".join(out) + "\n").encode(), urls


def transport_stream(data):
    # Keep only complete 188-byte MPEG transport packets inside the image wrapper.
    start = next((i for i in range(min(4096, len(data)))
                  if data[i:i + 188 * 6:188] == b"G" * 6), None)
    if start is None:
        raise ValueError("No MPEG transport stream found.")
    end = len(data) - (len(data) - start) % 188
    if data[start:end:188].count(71) != (end - start) // 188:
        raise ValueError("Incomplete video data.")
    return memoryview(data)[start:end]


class Player(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.path.startswith(PREFIX):
            return self.send_error(404)
        name = self.path[len(PREFIX):]
        match = re.fullmatch(r"(\d{1,5})\.ts", name)
        try:
            if name == "movie.m3u8":
                body, kind = self.server.manifest, "application/vnd.apple.mpegurl"
            elif match and int(match[1]) < len(self.server.urls):
                data = fetch(self.server.urls[int(match[1])], 32000000)
                body, kind = transport_stream(data), "video/mp2t"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (requests.RequestException, ValueError) as err:
            print("Unable to load segment.", str(err) if isinstance(err, ValueError) else "Network error.")
            self.send_error(502)


def main():
    print("Opening stream…  Space pauses, F toggles full screen, Q exits.", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), Player) as server:
        server.manifest, server.urls = playlist()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        source = f"http://127.0.0.1:{server.server_port}{PREFIX}movie.m3u8"
        options = ["-loglevel", "error", "-http_seekable", "0", "-i", source]
        try:
            if sys.argv[1:] == ["--test"]:
                return subprocess.call([FF / "ffmpeg", "-nostdin", "-progress", "pipe:1",
                                        *options, "-t", "12", "-an", "-f", "null", "-"])
            return subprocess.call([FF / "ffplay", "-autoexit", "-window_title", "Avengers - Doomsday",
                                    "-x", "1100", *options])
        finally:
            server.shutdown()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.RequestException:
        sys.exit("Could not connect to the stream. Check the internet connection.")
    except (ValueError, OSError) as e:
        sys.exit(str(e))
