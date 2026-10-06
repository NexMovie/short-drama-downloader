import sys
import re
import requests
import json
import os

def fetch_m3u8(page_url):
    print(f"[*] Navigating to {page_url}...")
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
    }
    
    try:
        response = requests.get(page_url, headers=headers, timeout=30)
        content = response.text
        
        # Extract title from the page
        title_match = re.search(r'<title>(.*?)</title>', content)
        title = title_match.group(1).split('|')[0].strip() if title_match else "video"
        # Sanitize filename
        title = re.sub(r'[^\w\-_\. ]', '_', title)
        
        # 1. Search for m3u8 links
        m3u8_links = re.findall(r'https?://[^\s"\'\\<>]*\.m3u8', content)
        
        if m3u8_links:
            # Prefer HD links if available, otherwise SD
            hd_links = [l for l in m3u8_links if "hd.m3u8" in l.lower()]
            sd_links = [l for l in m3u8_links if "sd.m3u8" in l.lower()]
            
            final_link = None
            if hd_links:
                final_link = hd_links[0]
            elif sd_links:
                final_link = sd_links[0]
            else:
                final_link = m3u8_links[0]
                
            return final_link, title

        # 2. Search for Netshort specific MP4 links if no m3u8 found
        if "netshort.com" in page_url:
            # Look for video.netshort.com links
            # These are often escaped or in JSON
            # More inclusive regex to allow characters like %
            print("Natshort start")
            netshort_links = re.findall(r'https://video\.netshort\.com/[^\s"\'\\<>]+', content)
            
            if netshort_links:
                # Filter for links that look like video content
                v_links = [l for l in netshort_links if "video_mp4" in l or "mime_type=video_mp4" in l.replace("\\u0026", "&").replace("&amp;", "&")]
                
                if not v_links:
                    # Fallback to any video.netshort links if no explicit mp4 found
                    v_links = [l for l in netshort_links if len(l) > 100] # Usually the long ones are tokens
                
                if v_links:
                    link = v_links[0]
                    # Robust cleaning
                    link = link.replace("&amp;", "&").replace("\\u0026", "&").split('\\')[0].split('"')[0].split("'")[0]
                    return link, title

    except Exception as e:
        print(f"[!] Error: {e}")
    
    return None, None

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 extract_m3u8.py <reelshort_url>")
        return

    page_url = sys.argv[1]
    m3u8_url, title = fetch_m3u8(page_url)

    if m3u8_url:
        print(f"[+] Found m3u8 URL: {m3u8_url}")
        print(f"[+] Episode Title: {title}")
        
        # Save both link and title
        data = {"url": m3u8_url, "title": title}
        with open("m3u8_link.txt", "w") as f:
            json.dump(data, f)
            
        print("[+] Saved data to m3u8_link.txt")
        print(f"[+] Ready to download. Run: python3 download_mp4.py")
    else:
        print("[!] No m3u8 link found.")

if __name__ == "__main__":
    main()
