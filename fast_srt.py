import os
import sys
from faster_whisper import WhisperModel

def generate_srt(video_path):
    print(f">>> Loading High-Accuracy Model (Large-V3)...")
    # This model is industry-standard for accuracy
    model = WhisperModel("large-v3", device="cpu", compute_type="int8")

    print(f">>> Transcribing: {video_path}")
    segments, info = model.transcribe(video_path, beam_size=5)

    srt_path = os.path.splitext(video_path)[0] + ".srt"
    
    with open(srt_path, "w", encoding="utf-8") as f:
        for i, segment in enumerate(segments, start=1):
            start = format_timestamp(segment.start)
            end = format_timestamp(segment.end)
            f.write(f"{i}\n{start} --> {end}\n{segment.text.strip()}\n\n")
    
    return srt_path

def format_timestamp(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    msec = int((seconds - int(seconds)) * 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{msec:03}"

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 fast_srt.py <video.mp4>")
    else:
        path = generate_srt(sys.argv[1])
        print(f"\nSUCCESS! High-accuracy SRT saved to: {path}")
