import requests
import re
import os
import subprocess
import sys

def download_shortflix(drama_url, start_ep, end_ep):
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
    }
    
    print(f"[*] Fetching ShortFlix drama page: {drama_url}")
    resp = requests.get(drama_url, headers=headers)
    html = resp.text
    
    # Extract all m3u8 links
    # Pattern: https://cdn1.nsstorage.space/.../.../.../hls/....m3u8
    # ShortFlix escaped characters in JSON: https:\/\/cdn1...
    all_links = re.findall(r'https?[:\\u002f]+[^\s"\'\\<>]*\.m3u8[^\s"\'\\<>]*', html)
    
    # Unescape URLs
    clean_links = [l.replace('\\u002f', '/').replace('\\/', '/').replace('\\', '') for l in all_links]
    
    # ShortFlix links usually contain the episode number in the path: /id/series_id/EP_NUM/...
    # Example: .../3b6736ad114433a1/15/zh_TW/...
    ep_map = {}
    for link in clean_links:
        # Try to find the episode number in the path (e.g., /15/)
        # Important: ShortFlix path has the EP num right after the series hash
        match = re.search(r'/[0-9a-f]{16}/(\d{1,3})/', link)
        if match:
            ep_num = int(match.group(1))
            if ep_num not in ep_map:
                ep_map[ep_num] = link

    print(f"[*] Found {len(ep_map)} episodes mapping on page.")
    
    downloaded = []
    failed = []
    
    for ep_num in range(start_ep, end_ep + 1):
        if ep_num not in ep_map:
            print(f"[!] Episode {ep_num} not found in extracted links. Skipping.")
            continue
            
        video_url = ep_map[ep_num]
        filename = f"Demon_Lord_Ep_{ep_num}.mp4"
        
        print(f"\n[+] Downloading Episode {ep_num}...")
        print(f"[*] URL: {video_url[:80]}...")
        
        # Detect ffmpeg path
        ffmpeg_bin = 'ffmpeg'
        common_paths = ['/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg']
        for p in common_paths:
            if os.path.exists(p):
                ffmpeg_bin = p
                break

        cmd = [
            ffmpeg_bin,
            '-y', # Overwrite if exists
            '-i', video_url,
            '-c', 'copy',
            '-bsf:a', 'aac_adtstoasc',
            filename
        ]
        
        try:
            subprocess.run(cmd, check=True)
            print(f"[OK] Saved to {filename}")
            downloaded.append(ep_num)
        except Exception as e:
            print(f"[!] ffmpeg failed for Ep {ep_num}: {e}")
            failed.append(ep_num)

    print("\n" + "="*30)
    print("[*] Batch Processing Finished")
    print(f"[+] Downloaded: {downloaded}")
    if failed:
        print(f"[!] Failed: {failed}")
    print("="*30)

if __name__ == "__main__":
    url = "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
    if len(sys.argv) >= 3:
        start = int(sys.argv[1])
        end = int(sys.argv[2])
    elif len(sys.argv) == 2:
        start = int(sys.argv[1])
        end = start
    else:
        start = 15
        end = 20
        
    download_shortflix(url, start, end)
