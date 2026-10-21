#!/usr/bin/env python3
"""
Tencent Video Downloader Script
Usage:
    python download_tencent.py "<tencent_url>" [--proxy <proxy_url>] [--output <dir>]
Example:
    python download_tencent.py "https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html"
"""

import sys
import os
import re
import json
import argparse
import subprocess
import urllib.request

def get_tencent_meta(cid=None, vid=None):
    headers = {"User-Agent": "Mozilla/5.0"}
    if cid:
        url = f"https://node.video.qq.com/x/api/float_vinfo2?cid={cid}"
    else:
        url = f"https://node.video.qq.com/x/api/float_vinfo2?vid={vid}"
    
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print(f"[!] Error fetching metadata: {e}")
        return None

def download_video(url, output_dir="./downloads", proxy=None):
    os.makedirs(output_dir, exist_ok=True)
    
    # Check yt-dlp presence
    yt_dlp = "yt-dlp"
    
    print(f"[*] Target URL: {url}")
    print(f"[*] Output Directory: {output_dir}")
    if proxy:
        print(f"[*] Using Proxy: {proxy}")
        
    cmd = [
        yt_dlp,
        "-o", os.path.join(output_dir, "%(title)s.%(ext)s"),
        "--no-playlist",
        "-f", "bestvideo+bestaudio/best",
        "--merge-output-format", "mp4"
    ]
    if proxy:
        cmd.extend(["--proxy", proxy])
    cmd.append(url)
    
    print("[*] Starting download...")
    res = subprocess.run(cmd)
    if res.returncode == 0:
        print("[+] Download successful!")
    else:
        print("\n[!] Download failed.")
        print("[!] Note: Tencent Video enforces regional copyright protection (Mainland China only).")
        print("[!] If you are outside China, please pass a Mainland China proxy using --proxy:")
        print("    python download_tencent.py <url> --proxy http://<china_proxy_ip>:<port>")

def main():
    parser = argparse.ArgumentParser(description="Download videos from Tencent Video (v.qq.com)")
    parser.add_argument("url", help="Tencent video or cover URL")
    parser.add_argument("--proxy", help="HTTP/SOCKS proxy for bypassing geo-restrictions", default=None)
    parser.add_argument("--output", help="Output directory", default="./downloads")
    
    args = parser.parse_args()
    
    # Extract CID and VID
    cid_match = re.search(r'/x/cover/([a-zA-Z0-9]+)(?:/([a-zA-Z0-9]+))?', args.url)
    cid = cid_match.group(1) if cid_match else None
    vid = cid_match.group(2) if (cid_match and cid_match.group(2)) else None
    
    if not vid:
        page_vid = re.search(r'/x/page/([a-zA-Z0-9]+)', args.url)
        if page_vid:
            vid = page_vid.group(1)

    print("=" * 60)
    print("🎬 Tencent Video Downloader")
    print("=" * 60)
    
    meta = get_tencent_meta(cid=cid, vid=vid)
    if meta and "c" in meta:
        c = meta["c"]
        print(f"[+] Title: {c.get('title')}")
        if c.get("video_ids"):
            print(f"[+] Total Episodes: {len(c.get('video_ids'))}")
        if c.get("pic"):
            print(f"[+] Poster: {c.get('pic')}")
        print("-" * 60)
        
    download_video(args.url, output_dir=args.output, proxy=args.proxy)

if __name__ == "__main__":
    main()
