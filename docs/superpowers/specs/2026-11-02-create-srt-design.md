# Source-first SRT creation

Approved in the conversation on 2026-11-02.

Add a `create_srt` MCP tool to the existing Python backend. It must inspect the
source URL before transcription, prefer original subtitles, convert text tracks
to UTF-8 SRT when necessary, and fall back to multilingual Whisper large-v3 only
after a successful check finds no original subtitles in the requested language.
Source inspection or subtitle download failures must stop the job, never silently
trigger Whisper. Provider automatic captions are identified separately and do not
count as original subtitles.

The backend runs a background task, returning an ID immediately; existing
`get_task` exposes progress, result paths, provenance, and failures. Inputs are
the source URL, output directory, optional language, optional existing local
video path, optional vocabulary prompt, and `original_only` (default false).
An existing local video does not bypass the source check. It can also supply
embedded text subtitles before Whisper is considered.

Whisper preserves the spoken language (`task=transcribe`), uses large-v3 with
beam search, voice activity detection and word timestamps, and produces an SRT
plus a JSON review report. Flag uncertain words/segments, repeated text, and
unlikely timestamps. Scores are heuristics, not calibrated accuracy percentages;
do not promise a perfect transcript or discard uncertain speech silently. Empty
or invalid output is an error. Never overwrite an existing SRT.

## Approaches

Chosen: backend service exposed through the existing MCP bridge. This preserves
the repository's backend-machine output-path semantics and reuses task polling.
A standalone-only script was offered but not selected. Cloud transcription and
OCR are outside this change; no third-party transcription account is needed.

## Runtime and contract

`POST /api/subtitles` returns HTTP 202 with a regular backend task of type
`SubtitleCreation`. Its config eventually contains `result` (SRT path, review
path, origin, language, source-check evidence and review count) or `error`.
GET `/api/tasks/{id}` remains the polling interface.

Heavy dependencies are optional in `backend/requirements-subtitles.txt`.
Whisper imports and model loading happen only on the fallback branch. First
transcription may download model weights; CPU transcription can take minutes.
Jobs require the local long-lived backend; in-process background tasks do not
survive restarts and are not suitable for a serverless deployment.

## Verification

Tests cover original precedence, conversion, automatic-caption separation,
source failures, embedded text subtitles, language matching, no overwrite,
Whisper quality flags, valid SRT timing, API task state, and MCP request shape.
Local HTTP fixtures exercise source extraction/download without provider access.
Live checks use the supplied Tencent URL and the previously downloaded MP4.

References: [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
[yt-dlp](https://github.com/yt-dlp/yt-dlp),
[Whisper large-v3 limitations](https://huggingface.co/openai/whisper-large-v3).
