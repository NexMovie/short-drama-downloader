# MMO Tools Backend API

Python FastAPI backend service for MMO automation tools including MergeVideo, Facebook, and TikTok automation, with MoneyPrinterTurbo integration.

## 🚀 Features

- **MergeVideo Service**: Video merging, watermarking, and trimming
- **Facebook Service**: Automated posting to multiple groups
- **TikTok Service**: Video upload automation
- **MoneyPrinterTurbo Integration**: AI-powered video generation
- **Task Management**: Background task processing with progress tracking
- **RESTful API**: Clean API design with FastAPI
- **CORS Support**: Ready for Tauri frontend integration

## 📦 Installation

### Prerequisites

- Python 3.11+
- FFmpeg (for video processing)
- ImageMagick (optional, for advanced effects)

### Setup

1. **Create virtual environment**:
```bash
cd backend
python -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
venv\Scripts\activate
```

2. **Install dependencies**:
```bash
pip install -r requirements.txt
```

3. **Configure environment**:
```bash
cp .env.example .env
# Edit .env with your settings
```

## 🎯 Usage

### Start the API server

```bash
python main.py
```

The API will be available at `http://127.0.0.1:8000`

### API Documentation

Once running, visit:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## 📚 API Endpoints

### 🎬 Movie & Drama Content

- `POST /api/movie/content` - Extract full movie/drama details, synopsis, poster, and all episode streaming links.
- `GET /api/movie/content?url=<drama_url>` - Same as POST via query string. Optional query parameter `&episode=<number>` resolves a fresh stream for that specific episode number (supported on ReelShort and Tencent Video).
- `GET /api/movie/supported-platforms` - List supported platforms (`ShortFlix`, `ReelShort`, `Tencent Video`).
- `GET /api/movie/detect?url=<drama_url>` - Detect platform from URL.
- `POST /api/movie/download` - Download single video or episode stream using yt-dlp/ffmpeg. Supports optional `proxy` for geo-restricted providers (e.g. Tencent Video mainland China proxy).

**Request Body (`POST /api/movie/content`)**:
```json
{
  "url": "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
}
```

**Response Format**:
```json
{
  "platform": "shortflix",
  "title": "What? The Demon Lord Is a CAT?",
  "slug": "what-the-demon-lord-is-a-cat",
  "description": "A mighty demon lord falls, reborn as a soft kitten...",
  "poster": "https://cdn1.nsstorage.space/.../cover.webp",
  "total_episodes": 68,
  "source_url": "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat",
  "episodes": [
    {
      "episode_number": 1,
      "title": "Episode 1",
      "stream_url": "https://cdn1.nsstorage.space/.../hls/...m3u8",
      "thumbnail": "https://cdn1.nsstorage.space/.../cover.webp",
      "duration": 75,
      "quality": "1080p",
      "page_url": "https://v.qq.com/x/cover/.../....html"
    }
  ]
}
```

### Faster segmented downloads through the API

The shared video download endpoint uses **8 concurrent fragments** by default
for yt-dlp's native HLS/DASH downloader. This overlaps segment requests without
changing the selected video/audio quality. MCP `download_video`, MCP
`download_videos`, and frontend requests to `/api/movie/download` use this setting.

Set this in the **backend's** environment or `backend/.env`, then restart the
backend:

```env
DOWNLOAD_CONCURRENT_FRAGMENTS=8
```

Accepted values are integers from 1 to 32; invalid values warn and fall back to 8.
Use 1 to restore serial fragment transfers, or try 2–4 if a provider throttles
concurrent requests. This is per download: three simultaneous videos at the
default setting can use roughly 24 fragment requests. More connections are not
always faster. Existing proxy settings continue to apply.

This accelerates segmented transfers when request latency is a bottleneck. It
does not accelerate direct MP4 transfers, metadata extraction, or the separate
ReelShort FFmpeg batch worker. Standalone scripts under `research/` also keep
their existing transfer settings. See the official
[yt-dlp download options](https://github.com/yt-dlp/yt-dlp#download-options).

To reproduce the local benchmark from the repository root:

```sh
backend/.venv/bin/python research/benchmark_hls.py
```

The benchmark creates temporary HLS video/audio, serves fragments on localhost
with 80 ms simulated delay, and compares 1 versus 8 workers over three runs each.
It verifies codec, packet counts and duration, uses fresh output files, and cleans
up the media afterward. It requires yt-dlp, FFmpeg and ffprobe, and contacts no
external provider. Its result demonstrates latency-bound HLS performance, not a
guaranteed speedup for every CDN or network.

### 📥 Tencent Video CLI Downloader (`research/download_tencent.py`)

A specialized CLI utility is available under `research/download_tencent.py` to download individual episodes or batch-download full Tencent Video series:

```bash
# Download a single episode
python3 research/download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b/k3323vscnc7.html"

# Download ALL episodes of a series
python3 research/download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b.html" --all

# Download a specific range of episodes (e.g. episodes 1 to 10)
python3 research/download_tencent.py "https://v.qq.com/x/cover/mzc003sgij7rb7b.html" --range 1 10

# Pass a proxy if outside mainland China
python3 research/download_tencent.py "<url>" --all --proxy "http://user:pass@china_ip:port"
```

### Task Management

- `GET /api/tasks` - Get all tasks
- `GET /api/tasks/{task_id}` - Get specific task
- `DELETE /api/tasks/{task_id}` - Delete a task
- `GET /api/stats` - Get task statistics

### SRT subtitles (local backend)

Install optional dependencies with `.venv/bin/python -m pip install -r requirements-subtitles.txt`.
FFmpeg and ffprobe must be on PATH. Restart the backend after installation.

`POST /api/subtitles` returns HTTP **202** and a `SubtitleCreation` task. Example:

```json
{
  "url": "https://v.qq.com/x/cover/mzc0032w2r38e6n/h33522xffjg.html",
  "language": "zh",
  "video_path": "/absolute/path/to/downloads/tencent-h33522xffjg.mp4",
  "output_dir": "./downloads/subtitles",
  "original_only": false
}
```

The source URL is checked even when `video_path` exists. Original subtitle tracks
are downloaded or converted to SRT first, followed by embedded text tracks.
Whisper large-v3 runs only if no original track matches. Source-check and original
download errors fail the task. `original_only: true` disables Whisper. Optional
`initial_prompt` provides vocabulary or names. Output remains in the spoken
language; this endpoint does not translate.

Poll `GET /api/tasks/{id}`. `config.stage` shows progress; `config.result` contains
SRT/review paths, origin, language, cue count, source-check evidence and review
count. Failure details appear in `config.error`. Each job writes a unique
directory and preserves existing files. Uncertain Whisper lines are flagged in
`review.json`; all transcription requires review and no accuracy percentage is
claimed. Model weights may download on the first run. This requires a local
long-lived process; Vercel returns 503. Backend restarts interrupt active work.

Run the complete backend unit suite from this directory:

```sh
PYTHONPATH=../movie-api .venv/bin/python -m unittest discover -s tests -v
```

Subtitle integration tests use a local HTTP video/subtitle fixture and real
yt-dlp/FFmpeg; they do not contact providers or download Whisper models.

### MergeVideo

- `POST /api/merge-video` - Merge multiple videos

**Request Body**:
```json
{
  "video_paths": ["video1.mp4", "video2.mp4"],
  "output_path": "merged_output.mp4",
  "transition": "fade",
  "audio_track": "background.mp3"
}
```

### Facebook

- `POST /api/facebook/post` - Post to Facebook groups

**Request Body**:
```json
{
  "content": "Your post content",
  "groups": ["group1", "group2"],
  "images": ["image1.jpg"],
  "schedule_time": "2024-01-20T10:00:00"
}
```

### TikTok

- `POST /api/tiktok/upload` - Upload video to TikTok

**Request Body**:
```json
{
  "video_path": "video.mp4",
  "caption": "Your caption",
  "hashtags": ["#viral", "#trending"],
  "music_id": "optional_music_id"
}
```

### MoneyPrinterTurbo Integration

- `POST /api/moneyprinter/generate` - Generate AI video
- `GET /api/moneyprinter/status` - Check MoneyPrinter availability

**Request Body**:
```json
{
  "topic": "How to make money online",
  "video_duration": 60,
  "video_aspect": "9:16",
  "voice_name": "zh-CN-XiaoxiaoNeural",
  "bgm_type": "random"
}
```

## 🔗 MoneyPrinterTurbo Integration

This backend can connect to [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) for AI video generation.

### Setup MoneyPrinterTurbo

1. Clone MoneyPrinterTurbo:
```bash
git clone https://github.com/harry0703/MoneyPrinterTurbo.git
cd MoneyPrinterTurbo
```

2. Follow their installation guide

3. Start MoneyPrinterTurbo API:
```bash
python main.py
```

4. Update `.env` in this backend:
```
MONEYPRINTER_API_URL=http://127.0.0.1:8080
MONEYPRINTER_ENABLED=true
```

## 🏗️ Project Structure

```
backend/
├── main.py                 # FastAPI application entry point
├── requirements.txt        # Python dependencies
├── .env.example           # Environment variables template
├── services/              # Business logic services
│   ├── video_merge.py    # Video processing service
│   ├── moneyprinter.py   # MoneyPrinter integration
│   ├── facebook.py       # Facebook automation
│   └── tiktok.py         # TikTok automation
├── models/               # Data models
├── utils/                # Utility functions
└── output/               # Generated files
    └── videos/          # Processed videos
```

## 🔧 Configuration

Edit `.env` file:

```env
# API Settings
API_HOST=127.0.0.1
API_PORT=8000

# MoneyPrinterTurbo
MONEYPRINTER_API_URL=http://127.0.0.1:8080

# Video Processing
VIDEO_OUTPUT_DIR=./output/videos
MAX_VIDEO_SIZE_MB=500

# Social Media Credentials
FACEBOOK_ACCESS_TOKEN=your_token
TIKTOK_CLIENT_KEY=your_key
```

## 🎨 Frontend Integration

The backend is designed to work with the Tauri + Vue frontend:

```typescript
// Example: Call merge video API
const response = await fetch('http://127.0.0.1:8000/api/merge-video', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    video_paths: ['video1.mp4', 'video2.mp4'],
    output_path: 'merged.mp4'
  })
});

const task = await response.json();
console.log('Task created:', task.id);
```

## 📝 Development

### Run in development mode with auto-reload:
```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### Run tests:
```bash
pytest tests/
```

## 🚀 Deployment

### Using Docker:
```bash
docker build -t mmo-backend .
docker run -p 8000:8000 mmo-backend
```

### Using systemd (Linux):
Create `/etc/systemd/system/mmo-backend.service`:
```ini
[Unit]
Description=MMO Tools Backend API
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/backend
Environment="PATH=/path/to/venv/bin"
ExecStart=/path/to/venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

## 📄 License

MIT License

## 🤝 Contributing

Contributions welcome! Please feel free to submit a Pull Request.

## 📧 Support

For issues and questions, please open an issue on GitHub.
