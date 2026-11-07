"""Source selection and quality checks; network/model boundaries are isolated."""

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from services.subtitles import SubtitleService, SubtitleError, write_transcript


SRT = "1\n00:00:00,000 --> 00:00:01,200\n你好，世界\n\n"


class SubtitleServiceTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root / "video.mp4"
        self.video.touch()
        self.service = SubtitleService()
        self.metadata = {"id": "video1", "language": "zh", "subtitles": {}, "automatic_captions": {}}
        self.probe = patch.object(self.service, "inspect_source", return_value=self.metadata).start()
        self.embedded = patch.object(self.service, "embedded_tracks", return_value=[]).start()
        self.transcribe = patch.object(self.service, "transcribe").start()
        self.addCleanup(patch.stopall)

    def create(self, **kwargs):
        return self.service.create("https://video.example/watch/1", str(self.root / "out"),
                                   video_path=str(self.video), **kwargs)

    def original(self, url, language, workdir):
        path = Path(workdir) / "source.srt"
        path.write_text(SRT, encoding="utf-8")
        return path

    def test_original_track_is_used_without_loading_whisper(self):
        self.metadata["subtitles"] = {"zh-Hans": [{"ext": "srt", "url": "https://cdn.example/original.srt"}]}
        with patch.object(self.service, "download_original", side_effect=self.original):
            result = self.create(language="zh")
        self.assertEqual(result["origin"], "original")
        self.assertEqual(result["language"], "zh-Hans")
        self.assertIn("你好，世界", Path(result["srt_path"]).read_text())
        self.transcribe.assert_not_called()
        self.assertEqual(result["source_check"]["original_languages"], ["zh-Hans"])

    def test_inspection_failure_never_falls_back(self):
        self.probe.side_effect = SubtitleError("Source inspection failed")
        with self.assertRaisesRegex(SubtitleError, "Source inspection failed"):
            self.create()
        self.transcribe.assert_not_called()

    def test_partial_playlist_failure_is_not_a_successful_source_check(self):
        metadata = json.dumps(self.metadata)
        with patch("services.subtitles.subprocess.run", return_value=subprocess.CompletedProcess(
            [], 0, stdout=metadata, stderr="WARNING: Failed to download m3u8 information: timed out")):
            with self.assertRaisesRegex(SubtitleError, "incomplete|Incomplete"):
                SubtitleService().inspect_source("https://example.com/video")

    def test_malformed_subtitle_inventory_does_not_mean_no_originals(self):
        metadata = {**self.metadata, "subtitles": {"zh": None}}
        with patch("services.subtitles.subprocess.run", return_value=subprocess.CompletedProcess(
            [], 0, stdout=json.dumps(metadata), stderr="")):
            with self.assertRaisesRegex(SubtitleError, "inventory"):
                SubtitleService().inspect_source("https://example.com/video")

    def test_original_download_failure_never_falls_back(self):
        self.metadata["subtitles"] = {"zh": [{"ext": "srt", "url": "https://cdn.example/source.srt"}]}
        with patch.object(self.service, "download_original", side_effect=SubtitleError("Subtitle download failed")):
            with self.assertRaisesRegex(SubtitleError, "Subtitle download failed"):
                self.create()
        self.transcribe.assert_not_called()

    def test_original_only_does_not_use_automatic_captions_or_whisper(self):
        self.metadata["automatic_captions"] = {"zh": [{"url": "https://cdn.example/auto.vtt"}]}
        with self.assertRaisesRegex(SubtitleError, "No original"):
            self.create(original_only=True)
        self.transcribe.assert_not_called()

    def test_multiple_languages_without_source_language_requires_selection(self):
        self.metadata.pop("language")
        self.metadata["subtitles"] = {"en": [{"url": "https://example/en.srt"}], "fr": [{"url": "https://example/fr.srt"}]}
        with self.assertRaisesRegex(SubtitleError, "language"):
            self.create()
        self.transcribe.assert_not_called()

    def test_embedded_text_subtitle_precedes_whisper(self):
        self.embedded.return_value = [{"index": 2, "codec_name": "subrip", "tags": {"language": "zho"}}]
        def extract(video, index, workdir):
            self.assertEqual(index, 2)
            return self.original(None, None, workdir)
        with patch.object(self.service, "extract_embedded", side_effect=extract):
            result = self.create(language="zh")
        self.assertEqual(result["origin"], "embedded")
        self.transcribe.assert_not_called()

    def test_iso_three_letter_embedded_languages_prefer_original(self):
        for embedded, requested in (("spa", "es"), ("por", "pt"), ("rus", "ru"), ("tha", "th")):
            with self.subTest(embedded=embedded):
                self.embedded.return_value = [{"index": 2, "codec_name": "subrip", "tags": {"language": embedded}}]
                with patch.object(self.service, "extract_embedded", side_effect=lambda video, index, directory: self.original(None, None, directory)):
                    result = self.create(language=requested)
                self.assertEqual(result["origin"], "embedded")
        self.transcribe.assert_not_called()

    def test_unknown_embedded_language_does_not_silently_trigger_whisper(self):
        self.embedded.return_value = [{"index": 2, "codec_name": "subrip", "tags": {}}]
        with self.assertRaisesRegex(SubtitleError, "unknown language"):
            self.create(language="zh")
        self.transcribe.assert_not_called()

    def test_full_embedded_track_precedes_forced_track_in_same_language(self):
        self.embedded.return_value = [
            {"index": 1, "codec_name": "subrip", "tags": {"language": "eng"}, "disposition": {"forced": 1}},
            {"index": 2, "codec_name": "subrip", "tags": {"language": "eng"}, "disposition": {"default": 1}},
        ]
        def extract(video, index, workdir):
            self.assertEqual(index, 2)
            return self.original(None, None, workdir)
        with patch.object(self.service, "extract_embedded", side_effect=extract):
            self.assertEqual(self.create(language="en")["origin"], "embedded")

    def test_live_chat_is_not_selected_as_original_subtitles(self):
        self.metadata["subtitles"] = {"live_chat": [{"ext": "json", "url": "https://example.com/chat"}]}
        with patch.object(self.service, "download_original", side_effect=AssertionError("Chat is not a subtitle")):
            with self.assertRaisesRegex(SubtitleError, "No original"):
                self.create(original_only=True)
        self.transcribe.assert_not_called()

    def test_no_tracks_triggers_whisper_with_requested_language_and_prompt(self):
        def speech(video, output, language, initial_prompt):
            self.assertEqual(language, "zh")
            self.assertEqual(initial_prompt, "周建国")
            Path(output).write_text(SRT, encoding="utf-8")
            return {"language": "zh", "requires_review": True, "flagged_segments": []}
        self.transcribe.side_effect = speech
        result = self.create(language="zh", initial_prompt="周建国")
        self.assertEqual(result["origin"], "whisper")
        self.assertTrue(result["requires_review"])
        self.assertEqual(json.loads(Path(result["review_path"]).read_text())["source_check"]["original_languages"], [])

    def test_existing_outputs_are_not_overwritten(self):
        self.metadata["subtitles"] = {"zh": [{"ext": "srt", "url": "https://cdn.example/source.srt"}]}
        with patch.object(self.service, "download_original", side_effect=self.original):
            first, second = self.create(), self.create()
        self.assertNotEqual(first["srt_path"], second["srt_path"])
        self.assertEqual(Path(first["srt_path"]).read_text(), SRT)

    def test_empty_original_is_an_error_without_whisper(self):
        self.metadata["subtitles"] = {"zh": [{"url": "https://cdn.example/empty.srt"}]}
        def empty(*args):
            path = self.root / "empty.srt"
            path.write_text("")
            return path
        with patch.object(self.service, "download_original", side_effect=empty):
            with self.assertRaisesRegex(SubtitleError, "empty|Empty"):
                self.create()
        self.transcribe.assert_not_called()


class TranscriptTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / "subtitles.srt"

    def segment(self, **kwargs):
        defaults = dict(start=0.9996, end=2.1, text="你好", avg_logprob=-0.2,
                        no_speech_prob=0.01, compression_ratio=1.1,
                        words=[SimpleNamespace(word="你好", start=1, end=2, probability=0.95)])
        return SimpleNamespace(**(defaults | kwargs))

    def test_rounds_milliseconds_and_keeps_original_language(self):
        report = write_transcript([self.segment()], self.output, "zh", 0.99)
        self.assertIn("00:00:01,000 --> 00:00:02,100\n你好", self.output.read_text())
        self.assertEqual(report["flagged_segments"], [])
        self.assertTrue(report["requires_review"])

    def test_low_confidence_is_retained_and_flagged(self):
        report = write_transcript([self.segment(avg_logprob=-1.4)], self.output, "zh", 0.99)
        self.assertEqual(report["flagged_segments"][0]["cue"], 1)
        self.assertIn("low_segment_confidence", report["flagged_segments"][0]["reasons"])
        self.assertIn("你好", self.output.read_text())

    def test_invalid_timestamps_or_no_speech_do_not_create_successful_srt(self):
        for segments in ([], [self.segment(end=-1)], [self.segment(start=float("nan"))]):
            with self.subTest(segments=segments), self.assertRaises(SubtitleError):
                write_transcript(segments, self.output, "zh", 0.99)
        self.assertFalse(self.output.exists())

    def test_repeated_segments_are_flagged(self):
        report = write_transcript([self.segment(start=i, end=i+1) for i in range(3)], self.output, "zh", 0.99)
        self.assertIn("repeated_text", report["flagged_segments"][-1]["reasons"])

    def test_whisper_preserves_language_and_uses_accuracy_settings(self):
        model = Mock()
        model.transcribe.return_value = ([self.segment()], SimpleNamespace(language="zh", language_probability=1))
        with patch("services.subtitles._whisper_model", return_value=model):
            SubtitleService().transcribe("video.mp4", self.output, "zh-CN", "周建国")
        arguments = model.transcribe.call_args.kwargs
        self.assertEqual(arguments["task"], "transcribe")
        self.assertEqual(arguments["language"], "zh")
        self.assertEqual(arguments["beam_size"], 5)
        self.assertTrue(arguments["vad_filter"])
        self.assertTrue(arguments["word_timestamps"])
        self.assertFalse(arguments["condition_on_previous_text"])


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is required for media integration tests")
class SubtitleHTTPTest(unittest.TestCase):
    """Run real yt-dlp/HTTP/FFmpeg against a local original-subtitle source."""

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:d=2",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", "-c:v", "mpeg4",
                        str(self.root / "video.mp4")], check=True, capture_output=True)
        (self.root / "zh.vtt").write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.200\n你好，世界\n\n", encoding="utf-8")
        (self.root / "index.html").write_text('<html><title>Original fixture</title><video controls src="video.mp4">'
                                               '<track kind="subtitles" src="zh.vtt" srclang="zh" label="Chinese">'
                                               '</video></html>')
        class QuietHandler(SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(self.root)))
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/index.html"

    def test_original_vtt_is_downloaded_and_converted_without_whisper(self):
        with patch("services.subtitles._whisper_model", side_effect=AssertionError("Whisper must not load")):
            result = SubtitleService().create(self.url, str(self.root / "out"), language="zh")
        self.assertEqual(result["origin"], "original")
        self.assertIn("00:00:00,000 --> 00:00:01,200\n你好，世界", Path(result["srt_path"]).read_text())
        self.assertEqual(result["cue_count"], 1)

    def test_unreachable_source_never_creates_srt_or_loads_model(self):
        with patch("services.subtitles._whisper_model", side_effect=AssertionError("Whisper must not load")):
            with self.assertRaises(SubtitleError):
                SubtitleService().create(f"http://127.0.0.1:{self.httpd.server_port}/missing.html", str(self.root / "out"))
        self.assertFalse((self.root / "out").exists())

    def test_installed_audio_decoder_accepts_video_input(self):
        # Characterizes the PyAV boundary that broke the first live Whisper run.
        from faster_whisper.audio import decode_audio
        audio = decode_audio(str(self.root / "video.mp4"))
        self.assertGreaterEqual(len(audio), 32000)
        self.assertEqual(audio.ndim, 1)


if __name__ == "__main__":
    unittest.main()
