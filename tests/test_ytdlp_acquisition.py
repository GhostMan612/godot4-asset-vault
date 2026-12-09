"""Tests for studio_service/ytdlp_acquisition.py (REA pass 3 §2.4).

Offline only: every test injects a fake YoutubeDL factory — no network
access, no downloads, no real yt-dlp extraction ever runs in the suite.
A real probe/download is a manual/forge-machine step, never a test.
"""

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from yt_dlp.utils import DownloadError  # noqa: E402

from studio_service.ytdlp_acquisition import (  # noqa: E402
    DEFAULT_FORMAT,
    DEFAULT_MAX_DURATION_S,
    DEFAULT_MAX_FILESIZE_BYTES,
    YTDLP_PIN,
    CapturingLogger,
    RecordingPostprocessorHook,
    RecordingProgressHook,
    YtdlpError,
    YtdlpRejected,
    acquire_audio,
    build_ytdlp_opts,
    make_match_filter,
    probe_url,
    run_with_deadline,
    sanitize_info_dict,
)

# Public IP literal: validate_http_url checks it directly, no DNS lookup,
# so the gate tests stay offline.
PUBLIC_URL = "https://8.8.8.8/watch?v=TEST1234567"

FAKE_INFO = {
    "id": "TEST1234567",
    "title": "Test Tone",
    "extractor": "youtube",
    "format_id": "140",
    "abr": 128,
    "asr": 44100,
    "duration": 42,
    "filesize": 123456,
    "requested_formats": [{"format_id": "140", "abr": 128}],
    "webpage_url": PUBLIC_URL,
}


class FakeYDL:
    """Stand-in for YoutubeDL: records opts, replays canned hook events."""

    def __init__(self, opts, info=None, error=None):
        self.opts = opts
        self.info = dict(info) if info is not None else dict(FAKE_INFO)
        self.error = error
        self.downloaded: list[str] = []
        self.extract_calls: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        self.extract_calls.append(url)
        if self.error is not None:
            raise self.error
        return dict(self.info)

    def download(self, urls):
        self.downloaded.extend(urls)
        if self.error is not None:
            raise self.error
        for hook in self.opts.get("progress_hooks", []):
            hook(
                {
                    "status": "downloading",
                    "filename": "/tmp/out/test.webm",
                    "tmpfilename": "/tmp/out/test.webm.part",
                    "downloaded_bytes": 100,
                    "total_bytes": None,  # unknown total: must not divide
                    "total_bytes_estimate": 1000,
                    "elapsed": 1.0,
                    "eta": 9,
                    "speed": 100.0,
                    "fragment_index": None,
                    "fragment_count": None,
                }
            )
            hook(
                {
                    "status": "finished",
                    "filename": "/tmp/out/test.webm",
                    "downloaded_bytes": 1000,
                    "total_bytes": 1000,
                    "elapsed": 2.0,
                    "eta": 0,
                    "speed": 500.0,
                }
            )
        for hook in self.opts.get("postprocessor_hooks", []):
            hook(
                {
                    "status": "started",
                    "postprocessor": "FFmpegExtractAudio",
                    "info_dict": {"filepath": "/tmp/out/test.webm"},
                }
            )
            hook(
                {
                    "status": "finished",
                    "postprocessor": "FFmpegExtractAudio",
                    "info_dict": {"filepath": "/tmp/out/test.m4a"},
                }
            )


class TestOpts(unittest.TestCase):
    def test_stdio_purity_recipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            opts = build_ytdlp_opts(tmp)
        self.assertTrue(opts["quiet"])
        self.assertTrue(opts["no_warnings"])
        self.assertTrue(opts["noprogress"])
        for forbidden in (
            "forceprint",
            "forcejson",
            "dump_single_json",
            "cookiefile",
            "cookiesfrombrowser",
            "username",
            "password",
        ):
            self.assertNotIn(forbidden, opts)
        self.assertIsInstance(opts["logger"], CapturingLogger)

    def test_audio_recipe_prefers_source_codec(self):
        with tempfile.TemporaryDirectory() as tmp:
            opts = build_ytdlp_opts(tmp)
        self.assertEqual(opts["format"], DEFAULT_FORMAT)
        self.assertEqual(opts["format"], "m4a/bestaudio/best")
        self.assertIn("acodec", opts["format_sort"])
        postprocessors = opts["postprocessors"]
        self.assertEqual(len(postprocessors), 1)
        self.assertEqual(postprocessors[0]["key"], "FFmpegExtractAudio")
        self.assertEqual(postprocessors[0]["preferredcodec"], "m4a")

    def test_single_item_only_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            opts = build_ytdlp_opts(tmp)
        self.assertTrue(opts["noplaylist"])
        self.assertTrue(opts["restrictfilenames"])
        self.assertEqual(opts["allowed_extractors"], ["youtube"])
        self.assertEqual(opts["max_filesize"], DEFAULT_MAX_FILESIZE_BYTES)
        self.assertEqual(opts["socket_timeout"], 30)
        self.assertFalse(opts["ignoreerrors"])

    def test_outtmpl_jailed_under_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            opts = build_ytdlp_opts(tmp)
            outtmpl = opts["outtmpl"]
        self.assertTrue(
            outtmpl.startswith(str(Path(tmp).resolve())),
            f"outtmpl escapes output dir: {outtmpl}",
        )
        self.assertIn("%(id)s", outtmpl)
        self.assertIn("%(ext)s", outtmpl)


class TestCapturingLogger(unittest.TestCase):
    def test_captures_all_levels_and_writes_nothing(self):
        log = CapturingLogger()
        log.debug("[debug] hello")
        log.warning("careful")
        log.error("boom")
        self.assertEqual(log.debug_lines, ["[debug] hello"])
        self.assertEqual(log.warning_lines, ["careful"])
        self.assertEqual(log.error_lines, ["boom"])
        self.assertIn("hello", log.text())


class TestMatchFilter(unittest.TestCase):
    def test_allows_short_small_item(self):
        self.assertIsNone(make_match_filter()(dict(FAKE_INFO)))

    def test_rejects_over_duration(self):
        info = dict(FAKE_INFO, duration=DEFAULT_MAX_DURATION_S + 1)
        verdict = make_match_filter()(info)
        self.assertIsNotNone(verdict)
        self.assertIn("duration", verdict)

    def test_rejects_over_filesize(self):
        info = dict(FAKE_INFO, filesize=DEFAULT_MAX_FILESIZE_BYTES + 1)
        verdict = make_match_filter()(info)
        self.assertIsNotNone(verdict)
        self.assertIn("size", verdict)

    def test_incomplete_playlist_entry_passes_through(self):
        info = dict(FAKE_INFO, duration=99999)
        self.assertIsNone(make_match_filter()(info, incomplete=True))


class TestHooks(unittest.TestCase):
    def test_progress_hook_unknown_total_is_indeterminate(self):
        hook = RecordingProgressHook()
        hook({"status": "bogus-status", "filename": "x"})
        self.assertEqual(hook.events, [])
        hook(
            {
                "status": "downloading",
                "filename": "x.webm",
                "downloaded_bytes": 50,
                "total_bytes": None,
                "total_bytes_estimate": None,
            }
        )
        self.assertIsNone(hook.fraction)  # no divide-by-zero on None total
        hook({"status": "finished", "filename": "x.webm"})
        self.assertEqual(hook.finished_filename, "x.webm")
        self.assertEqual(hook.fraction, 1.0)

    def test_postprocessor_hook_captures_true_final_path(self):
        hook = RecordingPostprocessorHook()
        hook(
            {
                "status": "started",
                "postprocessor": "FFmpegExtractAudio",
                "info_dict": {"filepath": "x.webm"},
            }
        )
        self.assertIsNone(hook.final_filepath)
        hook(
            {
                "status": "finished",
                "postprocessor": "FFmpegExtractAudio",
                "info_dict": {"filepath": "x.m4a"},
            }
        )
        self.assertEqual(hook.final_filepath, "x.m4a")
        self.assertEqual(len(hook.events), 2)


class TestSanitize(unittest.TestCase):
    def test_sanitize_returns_json_serializable_dict(self):
        cleaned = sanitize_info_dict(
            {"title": "t", "weird": object(), "tags": {"a", "b"}}
        )
        self.assertIsInstance(cleaned, dict)
        json.dumps(cleaned)  # must not raise
        self.assertEqual(cleaned["title"], "t")


class TestProbe(unittest.TestCase):
    def test_probe_returns_sanitized_info_without_downloading(self):
        factory = lambda opts: FakeYDL(opts)  # noqa: E731
        info = probe_url(PUBLIC_URL, ydl_factory=factory)
        self.assertEqual(info["title"], "Test Tone")
        self.assertEqual(info["format_id"], "140")
        json.dumps(info)

    def test_probe_blocks_non_http_scheme(self):
        with self.assertRaises(ValueError):
            probe_url(
                "file:///etc/passwd",
                ydl_factory=lambda opts: FakeYDL(opts),
            )

    def test_probe_blocks_private_ip_literal(self):
        with self.assertRaises(ValueError):
            probe_url(
                "http://127.0.0.1/watch?v=x",
                ydl_factory=lambda opts: FakeYDL(opts),
            )

    def test_probe_rejects_over_duration_policy(self):
        info = dict(FAKE_INFO, duration=3600)
        factory = lambda opts: FakeYDL(opts, info=info)  # noqa: E731
        with self.assertRaises(YtdlpRejected):
            probe_url(PUBLIC_URL, ydl_factory=factory)

    def test_probe_maps_download_error(self):
        factory = lambda opts: FakeYDL(  # noqa: E731
            opts, error=DownloadError("no suitable extractor")
        )
        with self.assertRaises(YtdlpError):
            probe_url(PUBLIC_URL, ydl_factory=factory)


class TestAcquire(unittest.TestCase):
    def test_acquire_records_final_path_and_provenance(self):
        seen: dict[str, FakeYDL] = {}

        def factory(opts):
            fake = FakeYDL(opts)
            seen["fake"] = fake
            return fake

        with tempfile.TemporaryDirectory() as tmp:
            outcome = acquire_audio(
                PUBLIC_URL, tmp, ydl_factory=factory, deadline_s=None
            )
        # True final path comes from the postprocessor hook, not the
        # pre-conversion download filename.
        self.assertEqual(outcome["filepath"], "/tmp/out/test.m4a")
        self.assertEqual(outcome["format_id"], "140")
        self.assertEqual(outcome["abr"], 128)
        self.assertEqual(outcome["asr"], 44100)
        self.assertEqual(outcome["yt_dlp_version"], YTDLP_PIN)
        self.assertEqual(outcome["provenance"]["licence"], "UNKNOWN")
        self.assertIn("UNVERIFIED", outcome["provenance"]["rights_basis"])
        self.assertIn("never stamp CC0-1.0", outcome["provenance"]["rights_basis"])
        json.dumps(outcome)
        self.assertEqual(seen["fake"].downloaded, [PUBLIC_URL])

    def test_acquire_rejects_before_download_when_probe_fails_policy(self):
        info = dict(FAKE_INFO, duration=3600)
        factory = lambda opts: FakeYDL(opts, info=info)  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(YtdlpRejected):
                acquire_audio(PUBLIC_URL, tmp, ydl_factory=factory)


class TestRunWithDeadline(unittest.TestCase):
    def test_fast_call_returns(self):
        self.assertEqual(run_with_deadline(lambda: 42, 5.0), 42)

    def test_slow_call_times_out_without_hanging_suite(self):
        start = time.monotonic()
        with self.assertRaises(TimeoutError):
            run_with_deadline(lambda: time.sleep(10), 0.2)
        self.assertLess(time.monotonic() - start, 5.0)


class TestPinRecorded(unittest.TestCase):
    def test_pin_matches_pass3_release(self):
        self.assertEqual(YTDLP_PIN, "2026.12.06")


if __name__ == "__main__":
    unittest.main()
