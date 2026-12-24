#!/opt/homebrew/bin/python3
"""Offer an on-demand MP4 attachment on this Mac for 1 hour."""
import runpy
import sys
import threading
import time
import subprocess
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer, HTTPServer

here = Path(__file__).resolve().parent
media = runpy.run_path(str(here / "Play.command"))
name = "Avengers-Doomsday-2026.mp4"
route = media["PREFIX"] + name
busy = threading.Lock()
test = "--test" in sys.argv

def segment(url):
    for attempt in range(4):
        try:
            return media["transport_stream"](media["fetch"](url, 32000000))
        except (ValueError, media["requests"].RequestException):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)

def feed(proc, urls, done):
    pool = ThreadPoolExecutor(6)
    try:
        pending = {}
        for i in range(len(urls)):
            if proc.poll() is not None:
                return
            for j in range(i, min(i + 6, len(urls))):
                if j not in pending:
                    pending[j] = pool.submit(segment, urls[j])
            proc.stdin.write(pending.pop(i).result())
        proc.stdin.close()
        done.set()
    except Exception:
        proc.kill()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

class Download(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def headers_for_movie(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()

    def do_HEAD(self):
        if self.path == route:
            self.headers_for_movie()
        else:
            self.send_error(404)

    def do_GET(self):
        if self.path != route:
            return self.send_error(404)
        if not busy.acquire(False):
            return self.send_error(409, "There is already a download running on this Mac")
        proc = None
        sent = False
        try:
            manifest, urls = media["playlist"]()
            if b"#EXT-X-ENDLIST" not in manifest:
                raise ValueError("Incomplete playlist")
            if test:
                urls = urls[:2]
            proc = subprocess.Popen([media["FF"] / "ffmpeg", "-nostdin", "-loglevel", "fatal",
                "-f", "mpegts", "-i", "pipe:0", "-map", "0:v:0", "-map", "0:a:0",
                "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+frag_keyframe+empty_moov+default_base_moof",
                "-frag_duration", "3000000", "-f", "mp4", "pipe:1"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            done = threading.Event()
            threading.Thread(target=feed, args=(proc, urls, done), daemon=True).start()
            while data := proc.stdout.read(131072):
                if not sent:
                    if data[4:8] != b"ftyp":
                        raise ValueError("No MP4 output")
                    self.headers_for_movie()
                    sent = True
                self.wfile.write(b"%x\r\n" % len(data) + data + b"\r\n")
            if proc.wait() or not done.wait(2) or not sent:
                raise ValueError("Interrupted transfer")
            self.wfile.write(b"0\r\n\r\n")
            print("Download completed.", flush=True)
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception:
            if not sent:
                self.send_error(502, "Cannot open the stream. The playlist link may have expired.")
            else:
                self.close_connection = True
        finally:
            if proc:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                proc.stdout.close()
            busy.release()

Server = HTTPServer if test else ThreadingHTTPServer
with Server(("127.0.0.1", 0), Download) as http:
    link = f"http://127.0.0.1:{http.server_port}{route}"
    print(link, flush=True)
    http.timeout = 30 if test else 1
    if not test:
        (here / "Download-Link.txt").write_text(link + "\n")
        print("Keep this window open until the MP4 finishes downloading.", flush=True)
        if "--serve" not in sys.argv:
            webbrowser.open(link)
    deadline = time.monotonic() + (60 if test else 3600)
    while time.monotonic() < deadline or busy.locked():
        http.handle_request()
        if test:
            break
