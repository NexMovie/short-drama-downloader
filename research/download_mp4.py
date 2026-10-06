
import subprocess
import os

def download():
    m3u8_file = "m3u8_link.txt"
    if not os.path.exists(m3u8_file):
        print("[!] File m3u8_link.txt not found. Run get_m3u8.py first.")
        return
        
    with open(m3u8_file, "r") as f:
        url = f.read().strip()
        
    print(f"[*] Starting download from: {url}")
    output_name = "vicious_episode.mp4"
    
    # Using ffmpeg to download and merge segments
    cmd = [
        "ffmpeg",
        "-i", url,
        "-c", "copy",
        "-bsf:a", "aac_adtstoasc",
        output_name
    ]
    
    try:
        subprocess.run(cmd, check=True)
        print(f"[+] Download complete: {output_name}")
    except subprocess.CalledProcessError as e:
        print(f"[!] ffmpeg error: {e}")

if __name__ == "__main__":
    download()
