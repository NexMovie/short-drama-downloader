import os
import sys
import re
import subprocess
import time
import json

# Ensure we can import from the current directory
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from extract_m3u8 import fetch_m3u8

def download_episode_range(base_url, start_ep, end_ep):
    """
    Downloads a range of episodes based on a base URL pattern.
    Example base_url: https://netshort.com/id/episode/kekuasaan-di-tangan-kucing-2040245690260520961-ep-10
    """
    
    # Try to identify the episode number in the URL to create a pattern
    # We look for '-ep-' followed by numbers at the end
    match = re.search(r'(.*-ep-)(\d+)(.*)', base_url)
    if not match:
        print("[!] Could not find episode pattern (e.g., -ep-10) in the URL.")
        return
    
    prefix = match.group(1)
    suffix = match.group(3)
    
    print(f"[*] Starting batch download for episodes {start_ep} to {end_ep}")
    
    for ep_num in range(start_ep, end_ep + 1):
        target_url = f"{prefix}{ep_num}{suffix}"
        print(f"\n{'='*60}")
        print(f"[*] Processing Episode {ep_num}")
        print(f"[*] URL: {target_url}")
        
        try:
            # 1. Extract the streaming link and title
            m3u8_url, title = fetch_m3u8(target_url)
            
            if not m3u8_url:
                print(f"[!] Failed to find streaming link for episode {ep_num}. Skipping.")
                continue
            
            # 2. Prepare the output filename
            # Use title if found, otherwise generic name
            if not title or title == "video":
                filename = f"episode_{ep_num}.mp4"
            else:
                # Sanitize title for filename
                clean_title = re.sub(r'[^\w\-_\. ]', '_', title)
                filename = f"{clean_title}.mp4"
            
            print(f"[+] Found Link: {m3u8_url[:50]}...")
            print(f"[*] Output: {filename}")
            
            # 3. Download using ffmpeg
            cmd = [
                "ffmpeg",
                "-i", m3u8_url,
                "-c", "copy",
                "-bsf:a", "aac_adtstoasc",
                filename,
                "-y"
            ]
            
            # Use subprocess to run the command
            result = subprocess.run(cmd, capture_output=False)
            
            if result.returncode == 0:
                print(f"[+] Successfully downloaded Episode {ep_num}")
            else:
                print(f"[!] ffmpeg failed for Episode {ep_num}")
                
        except Exception as e:
            print(f"[!] Unexpected error on Episode {ep_num}: {e}")
            
        # Small delay between requests
        time.sleep(2)

if __name__ == "__main__":
    # Default values
    BASE_URL = ""
    START = 0
    END = 0
    
    # Check if arguments are provided via command line
    if len(sys.argv) >= 4:
        BASE_URL = sys.argv[1]
        START = int(sys.argv[2])
        END = int(sys.argv[3])
    else:
        # Prompt user for input if arguments are missing
        print("\n--- Netshort Batch Downloader ---")
        BASE_URL = input("Enter Base Episode URL (e.g., ...-ep-10): ").strip()
        if not BASE_URL:
            print("[!] URL is required.")
            sys.exit(1)
            
        try:
            START = int(input("Enter START episode number: "))
            END = int(input("Enter END episode number: "))
        except ValueError:
            print("[!] Please enter valid numbers for the range.")
            sys.exit(1)
            
    download_episode_range(BASE_URL, START, END)
