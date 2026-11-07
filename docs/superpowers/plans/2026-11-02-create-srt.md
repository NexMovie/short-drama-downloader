# Source-first SRT Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Create SRT files from original subtitles first, using Whisper only when no matching original track exists.

**Architecture:** A focused subtitle service owns source probing, original extraction,
and the Whisper fallback. A backend router starts background jobs using the existing
task table. The MCP bridge exposes `create_srt` and existing task polling.

**Tech Stack:** Python, FastAPI, yt-dlp, FFmpeg/ffprobe, faster-whisper, unittest, MCP.

**Spec:** `docs/superpowers/specs/2026-11-02-create-srt-design.md`

## Global Constraints

- Check the source before Whisper; errors never mean no subtitles.
- Use multilingual large-v3, preserve language, report uncertainty honestly.
- Optional heavy dependencies; no model loading on original-subtitle jobs.
- Existing local video never bypasses the URL check. Never overwrite SRT output.
- Poll tasks; no promise of durable processing across backend restarts.

## Review Focus

- Provider warnings or malformed metadata must not enable an unsafe fallback.
- Language variants and multiple original tracks must select deterministically.
- Existing outputs and simultaneous jobs must not clobber one another.
- Silent audio, invalid timestamps and repetition must not look like verified accuracy.
- Failed source downloads and cancelled subprocesses must leave no successful task.

### Task 1: Source-first service and transcription

Files: `backend/services/subtitles.py`, `backend/tests/test_subtitles.py`,
`backend/requirements-subtitles.txt`.

Interface: `SubtitleService.create(url, output_dir, language=None, video_path=None,
initial_prompt=None, original_only=False, progress=None) -> dict`. Blocking media
work executes in a worker thread. Return SRT/report paths and provenance.

- [x] Write failing tests for original preference, unavailable language, probe and download failures, embedded subtitles, no overwrite, and Whisper review output.
- [x] Run `.venv/bin/python -m unittest discover -s tests -p test_subtitles.py -v` from backend; confirm missing service behavior.
- [x] Implement source inspection/extraction and validated SRT writing, then isolated Whisper transcription and quality reporting.
- [x] Run service tests, including real FFmpeg conversion and local HTTP source fixtures.

### Task 2: Backend tasks and MCP contract

Files: `backend/services/subtitle_controller.py`, `backend/main.py`,
`backend/models/task.py`, `mcp-server/server.py`, API and MCP tests.

Interfaces: `POST /api/subtitles` -> 202 task, `create_srt(...)` -> task;
existing `get_task` yields `config.result` or `config.error`.

- [x] Write and run failing API/MCP tests for validation, 202 response, completed/failed task state and request body.
- [x] Register router/type and MCP tool with write annotations; run work outside the event loop and serialize Whisper work.
- [x] Run backend and MCP suites; verify existing task endpoints accept the new task type.

### Task 3: Documentation and end-to-end verification

Files: `mcp-server/README.md`, `backend/README.md`, `README.md`,
`docs/backend-openapi.json`, this plan.

- [x] Document installation, source precedence, local runtime requirements, polling and accuracy limitations.
- [x] Refresh authoritative OpenAPI from the backend app.
- [x] Run the approved tool flow against the Tencent URL and local MP4, if model/runtime is available; report any unverified inference explicitly.
- [x] Run relevant suites and whitespace checks. Review the complete diff and resolve material findings.

## Execution record

The user approved the design and implementation. Continue inline without another
approval checkpoint. Preserve changes for review; do not push or publish.


Completed: backend 33 tests, MCP 12 tests, movie API 5 tests; all passed.
OpenAPI subtitle operation/schema parity, dependency compatibility and whitespace
checks passed. The existing backend suite requires PYTHONPATH=../movie-api.

Independent review found ISO language alias mismatches, first-stream selection
of forced subtitles, and live-chat pseudo-tracks. Each was reproduced with a
regression test and fixed before the final green suite. Additional regressions
cover incomplete playlist extraction and malformed subtitle inventories.

The first live inference exposed faster-whisper/PyAV incompatibility; the optional
requirements now pin compatible PyAV 16.1.0, verified with actual audio decoding.
A transient source failure stopped a second job without invoking Whisper.

Live MCP -> backend task -> Tencent source inspection -> local video -> Whisper
large-v3 -> SRT/review -> task polling completed for h33522xffjg (task 3). Output
has 58 cues and 30 heuristic review flags. Inspection found no original or
embedded text tracks. Transcript contains word errors and is a draft, not
human-verified accuracy evidence. Backend restarted with the final selection fixes.
