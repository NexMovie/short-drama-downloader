#!/usr/bin/env python3
"""
Tencent Video Downloader Script
Usage:
    # Download a single episode:
    python download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b/k3323vscnc7.html"

    # Download ALL episodes of a series:
    python download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b.html" --all
    python download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b/k3323vscnc7.html" --all

    # Download a specific range of episodes (e.g. episodes 1 to 10):
    python download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b.html" --range 1 10
"""

import sys
import os
import re
import json
import argparse
import subprocess
import urllib.request
import time

def extract_ids(url):
    clean_url = url.strip()
    cid_match = re.search(r'/x/cover/([a-zA-Z0-9]+)(?:/([a-zA-Z0-9]+))?', clean_url)
    if cid_match:
        return cid_match.group(1), cid_match.group(2)
    page_vid = re.search(r'/x/page/([a-zA-Z0-9]+)', clean_url)
    if page_vid:
        return None, page_vid.group(1)
    wetv_both = re.search(
        r'wetv\.vip/(?:[^?#]+/)?play/([a-zA-Z0-9]+)(?:-[^/?#]+)?/([a-zA-Z0-9]+)(?:-[^/?#]+)?',
        clean_url,
        re.I,
    )
    if wetv_both:
        return wetv_both.group(1), wetv_both.group(2)
    wetv_series = re.search(
        r'wetv\.vip/(?:[^?#]+/)?play/([a-zA-Z0-9]+)(?:-[^/?#]+)?/?(?:[?#]|$)',
        clean_url,
        re.I,
    )
    if wetv_series:
        return wetv_series.group(1), None
    q_cid = re.search(r'[?&]cid=([a-zA-Z0-9]+)', clean_url)
    q_vid = re.search(r'[?&]vid=([a-zA-Z0-9]+)', clean_url)
    return (q_cid.group(1) if q_cid else None), (q_vid.group(1) if q_vid else None)

def get_wetv_meta(url, cid=None, vid=None):
    target = url
    if "wetv.vip" not in url.lower():
        target = f"https://wetv.vip/en/play/{cid}/{vid}" if (cid and vid) else f"https://wetv.vip/en/play/{cid}"
    req = urllib.request.Request(target, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://wetv.vip/"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", "ignore")
        chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S)
        decoded = "".join(json.loads(f'"{c}"') for c in chunks)
        m = re.search(r'\{"locale":"[^"]+","cid":"[^"]*"', decoded)
        if not m:
            return None
        props, _ = json.JSONDecoder().raw_decode(decoded, m.start())
        album = props.get("album") or {}
        episodes = props.get("episodes") or []
        return {
            "c": {
                "title": album.get("title") or (props.get("video") or {}).get("title"),
                "pic": album.get("new_pic_vt_country_calc") or album.get("new_pic_hz_country_calc"),
                "video_ids": [ep["id"] for ep in episodes if isinstance(ep, dict) and ep.get("id")],
            }
        }
    except Exception as e:
        print(f"[!] Error fetching WeTV metadata: {e}")
        return None

def get_tencent_meta(cid=None, vid=None, url=None):
    if url and "wetv.vip" in url.lower():
        return get_wetv_meta(url, cid=cid, vid=vid)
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

def trigger_nordvpn(country="hk"):
    """Trigger NordVPN macOS connection via deep link if NordVPN is installed on macOS."""
    if sys.platform == "darwin" and os.path.exists("/Applications/NordVPN.app"):
        print(f"[*] Connecting NordVPN to {country.upper()}...")
        subprocess.run(["open", f"nordvpn://connect?country={country}"], check=False)
        time.sleep(4)
        return True
    return False

def download_video(url, output_dir="./downloads", filename=None, proxy=None, cookies=None, auto_vpn=True, vpn_country="hk"):
    os.makedirs(output_dir, exist_ok=True)
    
    # Try local venv yt-dlp first if available
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    venv_yt_dlp = os.path.join(repo_root, "backend", ".venv", "bin", "yt-dlp")
    yt_dlp = venv_yt_dlp if os.path.exists(venv_yt_dlp) else "yt-dlp"
    plugin_dir = os.path.join(repo_root, "backend", "yt_dlp_plugins")
    
    print(f"[*] Target URL: {url}")
    print(f"[*] Output Directory: {output_dir}")
    if proxy:
        print(f"[*] Using Proxy: {proxy}")
        
    out_tmpl = os.path.join(output_dir, filename if filename else "%(title)s.%(ext)s")
    cmd = [
        yt_dlp,
        "-o", out_tmpl,
        "--no-playlist",
        "--concurrent-fragments", "8",
        "-f", "bestvideo+bestaudio/best",
        "--merge-output-format", "mp4"
    ]
    if "wetv.vip" in url.lower() and os.path.isdir(plugin_dir):
        cmd.extend(["--plugin-dirs", plugin_dir])
    cookies = cookies or os.getenv("WETV_COOKIES_FILE") or os.getenv("TENCENT_COOKIES_FILE")
    if cookies and os.path.isfile(cookies):
        cmd.extend(["--cookies", cookies])
    if proxy:
        cmd.extend(["--proxy", proxy])
    cmd.append(url)
    
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        if res.stdout:
            print(res.stdout[-400:])
        print("[+] Download successful!")
        return True
    else:
        err = res.stderr or ""
        print("\n[!] Download failed.")
        # Auto-connect NordVPN if geo restriction is encountered
        if "geo restriction" in err.lower() and auto_vpn and trigger_nordvpn(vpn_country):
            print(f"[!] Geo-restriction detected. Triggered NordVPN {vpn_country.upper()}. Retrying download...")
            retry_res = subprocess.run(cmd)
            if retry_res.returncode == 0:
                print("[+] Download successful after connecting to NordVPN!")
                return True
        
        print(err[-500:] if err else "")
        print("[!] Note: Tencent Video enforces regional copyright protection (Mainland China only).")
        print("[!] You can connect NordVPN to Hong Kong or pass a proxy with --proxy.")
        return False

def main():
    parser = argparse.ArgumentParser(description="Download videos and full series from Tencent Video (v.qq.com)")
    parser.add_argument("url", help="Tencent video or cover URL")
    parser.add_argument("--all", action="store_true", help="Download ALL episodes in the series")
    parser.add_argument("--range", nargs=2, type=int, metavar=("START", "END"), help="Download a range of episodes (e.g. --range 1 10)")
    parser.add_argument("--vpn", action="store_true", help="Connect NordVPN to Hong Kong before downloading")
    parser.add_argument("--vpn-country", default="hk", help="Country code for NordVPN connection (default: hk)")
    parser.add_argument("--proxy", help="HTTP/SOCKS proxy for bypassing geo-restrictions", default=None)
    parser.add_argument("--cookies", help="Netscape cookies.txt file for VIP content", default=None)
    parser.add_argument("--output", help="Output directory", default="./downloads")
    
    args = parser.parse_args()
    
    # If user explicitly requested --vpn, connect first
    if args.vpn:
        trigger_nordvpn(args.vpn_country)
    
    # Extract CID and VID
    cid, vid = extract_ids(args.url)
    is_wetv = "wetv.vip" in args.url.lower()

    print("=" * 60)
    print("🎬 Tencent Video / WeTV Downloader")
    print("=" * 60)
    
    meta = get_tencent_meta(cid=cid, vid=vid, url=args.url)
    title = "Tencent Video"
    video_ids = []
    if meta and "c" in meta:
        c = meta["c"]
        title = c.get("title") or title
        video_ids = c.get("video_ids", [])
        print(f"[+] Title: {title}")
        if video_ids:
            print(f"[+] Total Episodes: {len(video_ids)}")
        if c.get("pic"):
            print(f"[+] Poster: {c.get('pic')}")
        print("-" * 60)

    # Determine series folder name
    safe_title = re.sub(r'[^\w\-_\. ]', '_', title).strip()
    series_output_dir = os.path.join(args.output, safe_title) if safe_title else args.output

    # Case 1: Batch download requested (--all or --range)
    if args.all or args.range or (cid and not vid):
        if not video_ids:
            print("[!] Could not retrieve episode list for this series.")
            print("[!] Falling back to single video download.")
            download_video(args.url, output_dir=series_output_dir, proxy=args.proxy, cookies=args.cookies)
            return

        total_episodes = len(video_ids)
        if args.range:
            start_ep, end_ep = args.range
            start_ep = max(1, start_ep)
            end_ep = min(total_episodes, end_ep)
        else:
            start_ep, end_ep = 1, total_episodes

        print(f"[*] Downloading episodes {start_ep} to {end_ep} of {total_episodes} for '{title}'...")
        print(f"[*] Target Directory: {series_output_dir}\n")

        success_count = 0
        fail_count = 0

        for ep_num in range(start_ep, end_ep + 1):
            ep_vid = video_ids[ep_num - 1]
            ep_url = (
                f"https://wetv.vip/en/play/{cid}/{ep_vid}"
                if is_wetv
                else f"https://v.qq.com/x/cover/{cid}/{ep_vid}.html"
            )
            filename = f"{safe_title} - EP{ep_num:02d} [{ep_vid}].%(ext)s"
            
            print(f"\n[{ep_num}/{end_ep}] Downloading Episode {ep_num} ({ep_vid})...")
            ok = download_video(ep_url, output_dir=series_output_dir, filename=filename, proxy=args.proxy, cookies=args.cookies)
            if ok:
                success_count += 1
            else:
                fail_count += 1
            
            time.sleep(1)

        print("\n" + "=" * 60)
        print(f"🏁 Download Summary: {success_count} succeeded, {fail_count} failed out of {end_ep - start_ep + 1} requested.")
        print(f"📁 Files saved in: {series_output_dir}")
        print("=" * 60)

    # Case 2: Single episode download
    else:
        print(f"[*] Downloading single video from: {args.url}")
        print("[*] Tip: Add --all to download all episodes of this series, or --range <start> <end> for a subset.\n")
        download_video(args.url, output_dir=series_output_dir, proxy=args.proxy, cookies=args.cookies)

if __name__ == "__main__":
    main()
