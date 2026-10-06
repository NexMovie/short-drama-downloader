import os
import json
import platform
import re
from datetime import timedelta
import sys

def get_capcut_projects_path():
    """Returns the platform-specific path where CapCut store projects."""
    if platform.system() == "Windows":
        return os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
    elif platform.system() == "Darwin":  # macOS
        return os.path.expanduser("~/Movies/CapCut/User Data/Projects/com.lveditor.draft")
    return None

def clean_text(text):
    """Remove CapCut formatting tags like [size], <color>, etc."""
    if not text:
        return ""
    # Remove tags like [size=...] or [/size]
    text = re.sub(r'\[/?\w+(=[^\]]+)?\]', '', text)
    # Remove tags like <color=...> or </color>
    text = re.sub(r'<[^>]+>', '', text)
    return text.strip()

def format_timestamp(milliseconds):
    """Convert milliseconds to SRT timestamp format (HH:MM:SS,mmm)."""
    td = timedelta(milliseconds=milliseconds)
    hours, remainder = divmod(td.total_seconds(), 3600)
    minutes, seconds = divmod(remainder, 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{int(hours):02}:{int(minutes):02}:{int(seconds):02},{millis:03}"

def extract_subtitles_from_json(data):
    """Unified logic to extract subtitles from CapCut JSON data."""
    # 1. Map material IDs to text content
    texts_map = {}
    materials = data.get("materials", {})
    if isinstance(materials, dict):
        for text_item in materials.get("texts", []):
            tid = text_item.get("id")
            # Try 'content' first, then 'recognize_text'
            content = text_item.get("content", "")
            # Sometimes content is a stringified JSON
            if content.startswith('{'):
                try:
                    content_json = json.loads(content)
                    content = content_json.get("text", content)
                except:
                    pass
            
            final_text = clean_text(content) or clean_text(text_item.get("recognize_text", ""))
            if final_text:
                texts_map[tid] = final_text

    subtitles = []
    
    # --- Method A: Traditional Tracks/Segments ---
    tracks = data.get("tracks", [])
    if isinstance(tracks, list):
        for track in tracks:
            # Type 1 or check for material_id in texts_map
            for segment in track.get("segments", []):
                material_id = segment.get("material_id")
                if material_id in texts_map:
                    timerange = segment.get("target_timerange")
                    if timerange:
                        start_ms = timerange.get("start", 0) / 1000
                        duration_ms = timerange.get("duration", 0) / 1000
                        subtitles.append({"start": start_ms, "end": start_ms + duration_ms, "text": texts_map[material_id]})

    # --- Method B: Fragment List (Modern Mac Versions/Auto-captions) ---
    extra_info = data.get("extra_info", {})
    if isinstance(extra_info, dict):
        fragments = extra_info.get("subtitle_fragment_info_list", [])
        if fragments and not subtitles: # Only if Method A found nothing
            for frag in fragments:
                f_start_ms = frag.get("start_time", 0) / 1000
                f_end_ms = frag.get("end_time", 0) / 1000
                cache_str = frag.get("subtitle_cache_info", "")
                if cache_str:
                    try:
                        cache_data = json.loads(cache_str)
                        for sentence in cache_data.get("sentence_list", []):
                            text = sentence.get("text", "")
                            if text:
                                s_start = sentence.get("start_time", f_start_ms)
                                s_end = sentence.get("end_time", f_end_ms)
                                if s_start > 10**9: # Microseconds
                                    s_start /= 1000
                                    s_end /= 1000
                                subtitles.append({"start": s_start, "end": s_end, "text": clean_text(text)})
                    except:
                        pass
    return sorted(subtitles, key=lambda x: x['start'])

def save_to_srt(subtitles, output_path):
    """Save extracted subtitles to an SRT file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        for i, sub in enumerate(subtitles, 1):
            f.write(f"{i}\n")
            f.write(f"{format_timestamp(sub['start'])} --> {format_timestamp(sub['end'])}\n")
            f.write(f"{sub['text']}\n\n")

def find_linked_video(data):
    """Extract first valid video path found in the project JSON."""
    materials = data.get("materials", {})
    if isinstance(materials, dict):
        for video in materials.get("videos", []):
            path = video.get("local_path") or video.get("path")
            if path and os.path.exists(path):
                return path
    return None

def process_project(project_dir, output_dir=None):
    """Process a single project directory."""
    project_id = os.path.basename(project_dir)
    
    # Check for content files
    content_file = os.path.join(project_dir, "draft_content.json")
    if not os.path.exists(content_file):
        content_file = os.path.join(project_dir, "draft_info.json")
    
    if not os.path.exists(content_file):
        return None

    # Get metadata for display name
    meta_file = os.path.join(project_dir, "draft_meta_info.json")
    project_name = project_id
    if os.path.exists(meta_file):
        try:
            with open(meta_file, 'r', encoding='utf-8') as f:
                meta_data = json.load(f)
                project_name = meta_data.get("draft_name", project_id)
        except:
            pass

    try:
        with open(content_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        subs = extract_subtitles_from_json(data)
        if not subs:
            return None
        
        # Determine output path
        # 1. Try to find the linked video file and put SRT next to it
        linked_video = find_linked_video(data)
        if linked_video:
            srt_path = os.path.splitext(linked_video)[0] + ".srt"
        else:
            # 2. Fallback to output_dir or project_dir
            safe_name = re.sub(r'[\\/*?:"<>|]', "_", project_name)
            if output_dir:
                srt_path = os.path.join(output_dir, f"{safe_name}.srt")
            else:
                srt_path = f"{safe_name}_subtitles.srt"

        save_to_srt(subs, srt_path)
        return srt_path
    except Exception as e:
        print(f"Error processing {project_id}: {e}")
        return None

def list_projects():
    base_path = get_capcut_projects_path()
    if not base_path or not os.path.exists(base_path):
        print("Could not find CapCut projects directory.")
        return
    
    print(f"{'Folder Name':<20} | {'Project Name':<30}")
    print("-" * 55)
    for folder in sorted(os.listdir(base_path)):
        proj_path = os.path.join(base_path, folder)
        if not os.path.isdir(proj_path): continue
        
        meta_file = os.path.join(proj_path, "draft_meta_info.json")
        name = "Unknown"
        if os.path.exists(meta_file):
            try:
                with open(meta_file, 'r', encoding='utf-8') as f:
                    name = json.load(f).get("draft_name", folder)
            except: pass
        print(f"{folder:<20} | {name:<30}")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--list":
        list_projects()
        return

    base_path = get_capcut_projects_path()
    
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        count = 0
        for folder in os.listdir(base_path):
            proj_path = os.path.join(base_path, folder)
            if os.path.isdir(proj_path):
                # Use current directory for output if no video linked
                res = process_project(proj_path, output_dir=os.getcwd())
                if res:
                    print(f"Extracted: {res}")
                    count += 1
        print(f"\nDone! Extracted {count} subtitle files.")
        return

    # Single project mode
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python extract_capcut_subs.py <project_folder_name>   (e.g. 0325)")
        print("  python extract_capcut_subs.py --all                  (extract all projects)")
        print("  python extract_capcut_subs.py --list                 (list all projects)")
        return

    project_id = sys.argv[1]
    proj_path = os.path.join(base_path, project_id)
    
    if not os.path.exists(proj_path):
        print(f"Error: Project folder '{project_id}' not found at {base_path}")
        return

    res = process_project(proj_path)
    if res:
        print(f"Success! Subtitles saved to: {res}")
    else:
        print("No subtitles found or error processing project.")

if __name__ == "__main__":
    main()
