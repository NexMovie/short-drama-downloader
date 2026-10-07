import os
import re
import subprocess
import sys

import requests


def download_shortflix(drama_url, start_ep=None, end_ep=None, output_dir="./downloads"):
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
    }

    # Detect if specific episode is in URL (e.g. /episode-1)
    ep_url_match = re.search(r"/episode-(\d+)", drama_url)
    if ep_url_match and start_ep is None:
        start_ep = int(ep_url_match.group(1))
        end_ep = start_ep

    # Extract clean series title slug
    series_match = re.search(r"/videos/([^/]+)", drama_url)
    series_slug = series_match.group(1) if series_match else "shortflix_series"
    # Normalize base drama URL (fetch series page to get all episode links)
    base_drama_url = re.sub(r"/episode-\d+.*", "", drama_url)

    if start_ep is None:
        start_ep = 1
    if end_ep is None:
        end_ep = start_ep

    os.makedirs(output_dir, exist_ok=True)

    print(f"[*] Drama: {series_slug}")
    print(f"[*] Target Episodes: {start_ep} to {end_ep}")
    print(f"[*] Fetching page: {base_drama_url}")

    resp = requests.get(base_drama_url, headers=headers)
    html = resp.text

    # Extract all m3u8 links
    all_links = re.findall(r'https?[:\\u002f]+[^\s"\'\\<>]*\.m3u8[^\s"\'\\<>]*', html)
    clean_links = [
        l.replace("\\u002f", "/").replace("\\/", "/").replace("\\", "")
        for l in all_links
    ]

    ep_map = {}
    for link in clean_links:
        match = re.search(r"/[0-9a-f]{16}/(\d{1,3})/", link)
        if match:
            ep_num = int(match.group(1))
            if ep_num not in ep_map:
                ep_map[ep_num] = link

    # If not found on base page, try the original URL passed
    if not ep_map and drama_url != base_drama_url:
        resp = requests.get(drama_url, headers=headers)
        html = resp.text
        all_links = re.findall(
            r'https?[:\\u002f]+[^\s"\'\\<>]*\.m3u8[^\s"\'\\<>]*', html
        )
        clean_links = [
            l.replace("\\u002f", "/").replace("\\/", "/").replace("\\", "")
            for l in all_links
        ]
        for link in clean_links:
            match = re.search(r"/[0-9a-f]{16}/(\d{1,3})/", link)
            if match:
                ep_num = int(match.group(1))
                if ep_num not in ep_map:
                    ep_map[ep_num] = link
            elif start_ep is not None and start_ep not in ep_map:
                ep_map[start_ep] = link

    print(f"[*] Found {len(ep_map)} episodes mapping.")

    downloaded = []
    failed = []

    # Detect ffmpeg path
    ffmpeg_bin = "ffmpeg"
    common_paths = ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"]
    for p in common_paths:
        if os.path.exists(p):
            ffmpeg_bin = p
            break

    for ep_num in range(start_ep, end_ep + 1):
        if ep_num not in ep_map:
            print(f"[!] Episode {ep_num} not found in extracted links. Skipping.")
            continue

        video_url = ep_map[ep_num]
        filename = os.path.join(output_dir, f"{series_slug}_Ep_{ep_num}.mp4")

        print(f"\n[+] Downloading Episode {ep_num}...")
        print(f"[*] URL: {video_url[:80]}...")

        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            video_url,
            "-c",
            "copy",
            "-bsf:a",
            "aac_adtstoasc",
            filename,
        ]

        try:
            subprocess.run(cmd, check=True)
            print(f"[OK] Saved to {filename}")
            downloaded.append(filename)
        except Exception as e:
            print(f"[!] ffmpeg failed for Ep {ep_num}: {e}")
            failed.append(ep_num)

    print("\n" + "=" * 40)
    print("[*] Finished!")
    print(f"[+] Downloaded files: {downloaded}")
    if failed:
        print(f"[!] Failed episodes: {failed}")
    print("=" * 40)
    return downloaded


if __name__ == "__main__":
    target_url = "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
    start_ep = None
    end_ep = None

    if len(sys.argv) >= 2:
        arg1 = sys.argv[1]
        if arg1.startswith("http://") or arg1.startswith("https://"):
            target_url = arg1
            if len(sys.argv) >= 3:
                start_ep = int(sys.argv[2])
                end_ep = int(sys.argv[3]) if len(sys.argv) >= 4 else start_ep
        else:
            start_ep = int(sys.argv[1])
            end_ep = int(sys.argv[2]) if len(sys.argv) >= 3 else start_ep

    download_shortflix(target_url, start_ep, end_ep)
