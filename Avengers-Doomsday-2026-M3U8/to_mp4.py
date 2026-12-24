#!/usr/bin/env python3

import argparse
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASE_DIR = Path(__file__).resolve().parent
LINK_FILE = BASE_DIR / "MP4-Link.txt"
OUTPUT = BASE_DIR / "video.mp4"

CHUNK_SIZE = 1024 * 1024
MAX_RETRIES = 5


def download(url, output):
    partial = output.with_suffix(output.suffix + ".part")

    if output.exists():
        print(f"Already downloaded: {output}")
        return

    for attempt in range(MAX_RETRIES):
        try:
            existing = partial.stat().st_size if partial.exists() else 0

            headers = {"User-Agent": "Mozilla/5.0"}

            if existing:
                headers["Range"] = f"bytes={existing}-"

            request = Request(url, headers=headers)

            with urlopen(request, timeout=30) as response:
                resumed = response.status == 206
                mode = "ab" if resumed else "wb"
                downloaded = existing if resumed else 0

                length = response.headers.get("Content-Length")
                total = downloaded + int(length) if length else 0

                start_time = time.time()
                start_bytes = downloaded

                with partial.open(mode) as file:
                    while True:
                        chunk = response.read(CHUNK_SIZE)

                        if not chunk:
                            break

                        file.write(chunk)
                        downloaded += len(chunk)

                        elapsed = max(time.time() - start_time, 0.001)
                        speed = (downloaded - start_bytes) / elapsed
                        speed_mb = speed / 1024 / 1024
                        downloaded_mb = downloaded / 1024 / 1024

                        if total:
                            percent = downloaded / total * 100
                            total_mb = total / 1024 / 1024

                            print(
                                f"\rDownloading: {percent:.2f}% | "
                                f"{downloaded_mb:.2f}/{total_mb:.2f} MB | "
                                f"{speed_mb:.2f} MB/s",
                                end="",
                                flush=True
                            )
                        else:
                            print(
                                f"\rDownloading: {downloaded_mb:.2f} MB | "
                                f"{speed_mb:.2f} MB/s",
                                end="",
                                flush=True
                            )

                if total and downloaded != total:
                    raise IOError("Incomplete download")

            partial.replace(output)

            print(f"\nSuccessfully saved: {output}")
            return

        except KeyboardInterrupt:
            print("\nPaused. Run again to resume.")
            return

        except Exception as error:
            print(f"\nAttempt {attempt + 1} failed: {error}")

            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)

    print("Download failed. Run again to resume.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="Direct MP4 URL")
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args()

    url = args.url

    if not url and LINK_FILE.exists():
        url = LINK_FILE.read_text().strip()

    if not url:
        parser.error("Provide --url or create MP4-Link.txt")

    download(url, Path(args.output))


if __name__ == "__main__":
    main()