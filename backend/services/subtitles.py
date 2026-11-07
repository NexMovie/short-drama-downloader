"""Original subtitles first, with an explicitly identified Whisper fallback."""

from functools import lru_cache
import json
import logging
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit


class SubtitleError(RuntimeError):
    pass


_WHISPER_LOCK = threading.Lock()
_TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text", "ttml"}


def _language_tag(language):
    parts = language.lower().replace("_", "-").split("-")
    if len(parts[0]) == 3:
        try:
            import pycountry
        except ImportError as exc:
            raise SubtitleError("Install backend/requirements-subtitles.txt for ISO language matching.") from exc
        entry = pycountry.languages.get(alpha_3=parts[0]) or pycountry.languages.get(bibliographic=parts[0])
        if entry:
            parts[0] = getattr(entry, "alpha_2", entry.alpha_3)
    return "-".join(parts)


def _base_language(language):
    return _language_tag(language).split("-")[0]


def _select_language(languages, requested, source_language=None):
    languages = sorted(languages)
    preferred = requested or source_language
    if preferred:
        exact = [lang for lang in languages if _language_tag(lang) == _language_tag(preferred)]
        matches = exact or [lang for lang in languages if _base_language(lang) == _base_language(preferred)]
        if matches:
            return matches[0]
        if requested:
            if any(_base_language(lang) in {"und", "unknown", "zxx", ""} for lang in languages):
                raise SubtitleError("An original subtitle track has an unknown language; verify its language before using Whisper.")
            return None
    if len(languages) > 1:
        raise SubtitleError("Multiple original subtitle languages are available; specify language: " + ", ".join(languages))
    return languages[0] if languages else None


def _run(command, timeout=180, source_check=False):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise SubtitleError(f"Missing executable {command[0]}; install the subtitle requirements and FFmpeg.") from exc
    except subprocess.TimeoutExpired as exc:
        raise SubtitleError("Subtitle source/media operation timed out; transcription was not started.") from exc
    if result.returncode:
        # Do not expose signed URLs, cookies, or proxy credentials in task responses.
        diagnostic = re.sub(r"https?://\S+", "[URL]", result.stderr[-1500:])
        diagnostic = re.sub(r"(?i)(token|password|cookie|authorization|api_key)[=:]\s*\S+", r"\1=[REDACTED]", diagnostic)
        logging.getLogger(__name__).warning("Subtitle subprocess failed: %s", diagnostic)
        raise SubtitleError(f"{Path(command[0]).name} failed during subtitle source/media processing (exit {result.returncode}). Check backend logs or the source's availability.")
    if source_check:
        # yt-dlp can return exit 0 after skipping failed playlists. An empty
        # subtitle inventory from that partial extraction is not evidence of absence.
        warnings = [line for line in result.stderr.splitlines() if "WARNING:" in line]
        presentation_warning = r'unable to extract (?:pinia data|OpenGraph (?:title|description)|thumbnail URL)|Extractor failed to obtain "title"|Falling back on generic information extractor'
        if any(not re.search(presentation_warning, warning, re.I) for warning in warnings):
            raise SubtitleError("Source inspection is incomplete due to a metadata or playlist warning; retry when the source is reachable. Whisper was not started.")
    return result.stdout


def _yt_dlp(*arguments, timeout=180, source_check=False):
    return _run([sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist",
                 "--socket-timeout", "20", "--retries", "1", *arguments], timeout=timeout, source_check=source_check)


def _validate_srt(path):
    try:
        import srt
    except ImportError as exc:
        raise SubtitleError("Install backend/requirements-subtitles.txt in the backend environment.") from exc
    text = Path(path).read_text(encoding="utf-8-sig")
    if not text.strip():
        raise SubtitleError("The subtitle file is empty.")
    try:
        cues = list(srt.parse(text, ignore_errors=False))
    except (srt.SRTParseError, ValueError) as exc:
        raise SubtitleError("The source did not produce valid SRT subtitles.") from exc
    previous = -1
    for cue in cues:
        start, end = cue.start.total_seconds(), cue.end.total_seconds()
        if start < 0 or start < previous or end <= start or not cue.content.strip():
            raise SubtitleError("The source SRT contains invalid timestamps or empty cues.")
        previous = start
    if not cues:
        raise SubtitleError("The source SRT contains no subtitle cues.")
    return len(cues)


def _timestamp(seconds):
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"


def write_transcript(segments, output, language, language_probability):
    """Retain uncertain speech and report heuristics without claiming measured accuracy."""
    blocks, flags, details = [], [], []
    previous_start, previous_text, repeats = -1, None, 0
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        start, end = segment.start, segment.end
        if not all(math.isfinite(t) for t in (start, end)) or start < 0 or start < previous_start or round(end*1000) <= round(start*1000):
            raise SubtitleError("Whisper returned invalid subtitle timestamps; no SRT was saved.")
        previous_start = start
        reasons = []
        if segment.avg_logprob < -1:
            reasons.append("low_segment_confidence")
        if segment.no_speech_prob > 0.6:
            reasons.append("possible_non_speech")
        if segment.compression_ratio > 2.4:
            reasons.append("possible_repetition")
        words = [{"text": word.word, "start": word.start, "end": word.end,
                  "probability": word.probability} for word in (segment.words or [])]
        if any(word["probability"] < 0.7 for word in words):
            reasons.append("low_word_confidence")
        normalized = re.sub(r"\W+", "", text).casefold()
        repeats = repeats + 1 if normalized == previous_text else 1
        previous_text = normalized
        if repeats >= 3:
            reasons.append("repeated_text")
        if end - start > 8:
            reasons.append("long_cue")
        cue = len(blocks) + 1
        detail = {"cue": cue, "start": start, "end": end, "text": text,
                  "avg_logprob": segment.avg_logprob, "no_speech_prob": segment.no_speech_prob,
                  "words": words, "reasons": reasons}
        details.append(detail)
        if reasons:
            flags.append(detail)
        blocks.append(f"{cue}\n{_timestamp(start)} --> {_timestamp(end)}\n{text}\n\n")
    if not blocks:
        raise SubtitleError("No speech was transcribed; no SRT was saved.")
    with Path(output).open("x", encoding="utf-8") as file:
        file.write("".join(blocks))
    return {"model": "large-v3", "language": language, "language_probability": language_probability,
            "requires_review": True, "human_verified": False, "cue_count": len(blocks),
            "flagged_segments": flags, "segments": details,
            "notice": "Confidence scores are diagnostic heuristics, not accuracy percentages. Unflagged text can still be wrong; review against the audio."}


@lru_cache(maxsize=1)
def _whisper_model():
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise SubtitleError("Whisper is unavailable. Install backend/requirements-subtitles.txt; original subtitles never require model loading.") from exc
    return WhisperModel("large-v3", device="cpu", compute_type="int8")


class SubtitleService:
    def inspect_source(self, url):
        try:
            data = json.loads(_yt_dlp("--dump-single-json", "--skip-download", url, source_check=True))
        except (json.JSONDecodeError, TypeError) as exc:
            raise SubtitleError("Source inspection returned invalid metadata; transcription was not started.") from exc
        if not isinstance(data, dict) or not isinstance(data.get("subtitles"), dict) or not data.get("id"):
            raise SubtitleError("Source inspection did not return a subtitle inventory; transcription was not started.")
        if any(not isinstance(language, str) or not isinstance(tracks, list)
               or any(not isinstance(track, dict) for track in tracks)
               for language, tracks in data["subtitles"].items()):
            raise SubtitleError("Source inspection returned a malformed subtitle inventory; transcription was not started.")
        return data

    def download_original(self, url, language, workdir):
        _yt_dlp("--skip-download", "--write-subs", "--no-write-auto-subs",
                "--sub-langs", re.escape(language) + "$", "--sub-format", "srt/vtt/ass/ttml/best",
                "--convert-subs", "srt", "-o", str(Path(workdir) / "source.%(ext)s"), url)
        files = list(Path(workdir).glob("*.srt"))
        if len(files) != 1:
            raise SubtitleError("The original subtitle track was advertised but could not be downloaded as SRT; Whisper was not started.")
        return files[0]

    def download_media(self, url, workdir):
        _yt_dlp("-f", "bestvideo+bestaudio/best", "--merge-output-format", "mkv",
                "-o", str(Path(workdir) / "media.%(ext)s"), url, timeout=1800)
        files = [p for p in Path(workdir).glob("media.*") if p.suffix not in {".part", ".ytdl", ".json"}]
        if len(files) != 1:
            raise SubtitleError("Could not identify the downloaded media file.")
        return files[0]

    def embedded_tracks(self, video):
        try:
            data = json.loads(_run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)], timeout=60))
            streams = data["streams"]
            if not isinstance(streams, list):
                raise ValueError("Invalid stream list")
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise SubtitleError("Could not inspect embedded subtitle tracks; Whisper was not started.") from exc
        return [stream for stream in streams if stream.get("codec_type") == "subtitle" and stream.get("codec_name") in _TEXT_CODECS]

    def extract_embedded(self, video, index, workdir):
        output = Path(workdir) / "embedded.srt"
        _run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(video), "-map", f"0:{index}",
              "-c:s", "srt", str(output)])
        return output

    def transcribe(self, video, output, language, initial_prompt):
        # One cached model and one inference at a time bound local CPU/RAM usage.
        with _WHISPER_LOCK:
            model = _whisper_model()
            segments, info = model.transcribe(
                str(video), task="transcribe", language=_base_language(language) if language else None,
                initial_prompt=initial_prompt, beam_size=5, best_of=5,
                vad_filter=True, word_timestamps=True, condition_on_previous_text=False,
                hallucination_silence_threshold=2,
            )
            return write_transcript(segments, output, info.language, info.language_probability)

    def create(self, url, output_dir, language=None, video_path=None, initial_prompt=None,
               original_only=False, progress=None):
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise SubtitleError("A valid HTTP(S) source URL is required.")
        notify = progress or (lambda percent, stage: None)
        notify(5, "checking_source")
        metadata = self.inspect_source(url)  # This must succeed, even when video_path exists.
        originals = {lang: tracks for lang, tracks in metadata["subtitles"].items() if tracks and lang != "live_chat"}
        selected = _select_language(originals, language, metadata.get("language"))
        evidence = {"status": "checked", "video_id": metadata["id"], "extractor": metadata.get("extractor_key"),
                    "original_languages": sorted(originals),
                    "automatic_caption_languages": sorted(metadata.get("automatic_captions") or {}),
                    "requested_language": language}
        with tempfile.TemporaryDirectory(prefix="drama-subtitles-") as workdir:
            report = {"requires_review": False, "flagged_segments": [], "human_verified": False}
            if selected:
                notify(30, "downloading_original_subtitles")
                subtitle = self.download_original(url, selected, workdir)
                origin = "original"
            else:
                notify(20, "inspecting_media")
                video = Path(video_path).expanduser().resolve() if video_path else self.download_media(url, workdir)
                if not video.is_file():
                    raise SubtitleError("The supplied video_path is not a file on the backend machine.")
                embedded = self.embedded_tracks(video)
                by_language = {}
                def track_priority(track):
                    disposition = track.get("disposition") or {}
                    return (not disposition.get("forced", 0), bool(disposition.get("default", 0)))
                for track in embedded:
                    tag = _language_tag((track.get("tags") or {}).get("language") or "und")
                    if tag not in by_language or track_priority(track) > track_priority(by_language[tag]):
                        by_language[tag] = track
                embedded_language = _select_language(by_language, language, metadata.get("language"))
                evidence["embedded_text_languages"] = sorted(by_language)
                if embedded_language:
                    notify(40, "extracting_embedded_subtitles")
                    track = by_language[embedded_language]
                    subtitle = self.extract_embedded(video, track["index"], workdir)
                    selected, origin = embedded_language, "embedded"
                    if (track.get("disposition") or {}).get("forced"):
                        report.update(requires_review=True, warnings=["Only forced subtitles were available; these may omit dialogue."])
                elif original_only:
                    raise SubtitleError("No original subtitles were found for the requested language. Whisper is disabled by original_only.")
                else:
                    notify(50, "transcribing_with_whisper")
                    subtitle = Path(workdir) / "whisper.srt"
                    report = self.transcribe(video, subtitle, language, initial_prompt)
                    selected, origin = report["language"], "whisper"
            cue_count = _validate_srt(subtitle)
            notify(95, "saving_subtitles")
            directory = Path(output_dir).expanduser().resolve()
            directory.mkdir(parents=True, exist_ok=True)
            prefix = re.sub(r"[^A-Za-z0-9_-]", "_", str(metadata["id"]))[:60]
            job_dir = Path(tempfile.mkdtemp(prefix=prefix + "-", dir=directory))
            target = job_dir / "subtitles.srt"
            shutil.copyfile(subtitle, target)
            report.update(origin=origin, source_check=evidence, language=selected, cue_count=cue_count)
            review_path = job_dir / "review.json"
            review_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        notify(100, "completed")
        return {"srt_path": str(target), "review_path": str(review_path), "origin": origin,
                "language": selected, "cue_count": cue_count, "source_check": evidence,
                "requires_review": report["requires_review"], "review_count": len(report["flagged_segments"])}
