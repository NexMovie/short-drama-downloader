import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime

# Paths
CAPCUT_APP_PATH = "/Users/sokhorn/Desktop/CapCut - V4.app"
CAPCUT_PROJECTS_DIR = os.path.expanduser(
    "~/Movies/CapCut/User Data/Projects/com.lveditor.draft"
)

# Ensure extraction logic is imported
import extract_capcut_subs


def run_applescript(script):
    subprocess.run(["osascript", "-e", script])


def automate_auto_captions():
    print(">>> Triggering UI Scripting...")
    # Robust script that searches for buttons by name/tab
    script = """
    tell application "System Events"
        tell process "CapCut"
            set frontmost to true
            delay 2
            
            -- Try to find and click 'Text' tab at the top
            click (first button whose name is "Text")
            delay 1
            
            -- Click 'Auto captions' on the left side
            click (first button whose name is "Auto captions")
            delay 1
            
            -- Click 'Create' to start the actual transcription
            click (first button whose name is "Create")
        end tell
    end tell
    """
    run_applescript(script)


def create_project(video_path):
    video_filename = os.path.basename(video_path)
    abs_video_path = os.path.abspath(video_path)
    # Give it a unique ID
    project_id = datetime.now().strftime("%m%d_%H%M%S")
    project_dir = os.path.join(CAPCUT_PROJECTS_DIR, project_id)

    if not os.path.exists(project_dir):
        os.makedirs(project_dir)

    m_id = str(uuid.uuid4()).upper()
    s_id = str(uuid.uuid4()).upper()

    # 60 mins duration default (will get clipped to actual video length by CapCut)
    duration = 3600000000

    track_segment = {
        "id": s_id,
        "material_id": m_id,
        "render_index": 0,
        "source_timerange": {"duration": duration, "start": 0},
        "target_timerange": {"duration": duration, "start": 0},
        "type": "video",
    }

    draft_info = {
        "canvas_config": {"height": 1080, "ratio": "original", "width": 1920},
        "materials": {
            "videos": [
                {
                    "id": m_id,
                    "path": abs_video_path,
                    "type": "video",
                    "material_name": video_filename,
                }
            ]
        },
        "tracks": [
            {
                "id": str(uuid.uuid4()).upper(),
                "type": "video",
                "segments": [track_segment],
            }
        ],
        "version": 360000,
    }

    meta_info = {
        "draft_name": f"AUTO_{video_filename}",
        "create_time": int(time.time()),
        "tm_draft_modified": int(time.time()),
    }

    with open(os.path.join(project_dir, "draft_meta_info.json"), "w") as f:
        json.dump(meta_info, f)
    with open(os.path.join(project_dir, "draft_info.json"), "w") as f:
        json.dump(draft_info, f)

    return project_id, project_dir


def poll_for_subtitles(project_dir, timeout=300):
    """Wait for CapCut to save the subtitles. Extended to 5 mins."""
    print(">>> Watching for subtitles in CapCut...")
    start_time = time.time()

    while time.time() - start_time < timeout:
        info_file = os.path.join(project_dir, "draft_info.json")
        if not os.path.exists(info_file):
            info_file = os.path.join(project_dir, "draft_content.json")

        if os.path.exists(info_file):
            try:
                with open(info_file, "r", encoding="utf-8") as f:
                    data = json.load(f)

                subs = extract_capcut_subs.extract_subtitles_from_json(data)
                if subs:
                    print(f"\nDetected {len(subs)} subtitle blocks!")
                    return subs
            except:
                pass

        time.sleep(3)
        sys.stdout.write(".")
        sys.stdout.flush()

    return None


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 auto_srt.py <path_to_video.mp4>")
        return

    video_path = sys.argv[1]
    pid, pdir = create_project(video_path)
    subprocess.run(["open", "-a", CAPCUT_APP_PATH])

    # Run the click automation
    automate_auto_captions()

    # Start polling
    subs = poll_for_subtitles(pdir)

    if subs:
        srt_name = os.path.splitext(video_path)[0] + ".srt"
        extract_capcut_subs.save_to_srt(subs, srt_name)
        print(f"\nSUCCESS! SRT saved to: {srt_name}")
    else:
        print("\nTimeout: Please check if the 'Create' button was clicked in CapCut.")


if __name__ == "__main__":
    main()
