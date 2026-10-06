import os
import json
import uuid
import time
import subprocess
from datetime import datetime

# Path to your CapCut application
CAPCUT_APP_PATH = "/Users/sokhorn/Desktop/CapCut - V4.app"
CAPCUT_PROJECTS_DIR = os.path.expanduser("~/Movies/CapCut/User Data/Projects/com.lveditor.draft")

def run_applescript(script):
    subprocess.run(["osascript", "-e", script])

def automate_auto_captions():
    print("Running GUI Automation...")
    # This script will click the relative screen coordinates where CapCut buttons usually are
    script = """
    tell application "System Events"
        tell process "CapCut"
            set frontmost to true
            delay 3
            
            -- Click 'Text' tab (Top left area)
            click at {120, 50}
            delay 1.5
            
            -- Click 'Auto captions' on the left sidebar
            click at {120, 200}
            delay 1.5
            
            -- Click 'Create' button (Bottom right of the panel)
            click at {250, 600}
        end tell
    end tell
    """
    run_applescript(script)

def create_capcut_project(video_path):
    if not os.path.exists(video_path):
        print(f"Error: Video file not found: {video_path}")
        return

    video_filename = os.path.basename(video_path)
    project_id = datetime.now().strftime("%m%d_%H%M%S")
    project_dir = os.path.join(CAPCUT_PROJECTS_DIR, project_id)
    
    if not os.path.exists(project_dir):
        os.makedirs(project_dir)

    # Note: Modern CapCut projects need a basic folder structure
    meta_info = {
        "draft_name": f"AUTO_{video_filename}",
        "create_time": int(time.time()),
        "tm_draft_modified": int(time.time()),
    }
    with open(os.path.join(project_dir, "draft_meta_info.json"), "w") as f:
        json.dump(meta_info, f)

    draft_info = {
        "canvas_config": {"height": 1080, "ratio": "original", "width": 1920},
        "materials": {
            "videos": [{"id": str(uuid.uuid4()).upper(), "path": os.path.abspath(video_path), "type": "video", "material_name": video_filename}]
        },
        "tracks": [],
        "version": 360000
    }
    with open(os.path.join(project_dir, "draft_info.json"), "w") as f:
        json.dump(draft_info, f)

    print(f"New Project Created: {project_id}")
    subprocess.run(["open", "-a", CAPCUT_APP_PATH])
    
    automate_auto_captions()
    
    print("\n[!] IMPORTANT: You must have 'Video on timeline' for Auto Captions to work.")
    print(f"Once captions appear, run: python3 extract_capcut_subs.py {project_id}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python3 send_to_capcut.py <path_to_video.mp4>")
    else:
        create_capcut_project(sys.argv[1])
