"""P04 sandbox helper (M45/M36): evil paths rejected, dimensions clamped.

Offline, stdlib-only plus the sandbox module itself. No live services.
"""

import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.path_sandbox import (  # noqa: E402
    MAX_IMAGE_DIMENSION,
    MIN_IMAGE_DIMENSION,
    clamp_dimension,
    clamp_sfx_duration,
    clamp_sprite_grid,
    join_under,
    sandboxed_path,
    sanitize_cue_id,
    validate_http_url,
)


class TestSandboxedPath(unittest.TestCase):
    def test_relative_path_stays_under_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(sandboxed_path("a/b/c.txt", root), root / "a" / "b" / "c.txt")

    def test_dotdot_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for evil in ("../escape.txt", "a/../../escape.txt"):
                with self.subTest(evil=evil):
                    with self.assertRaises(ValueError):
                        sandboxed_path(evil, root)

    def test_backslash_escape_is_windows_only(self):
        # On POSIX a backslash is a legal filename character, not a
        # separator, so "..\\escape.txt" is an ordinary file inside the
        # root here. (On Windows the same string is an escape and the
        # sandbox rejects it via resolve().)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                sandboxed_path("..\\escape.txt", root), root / "..\\escape.txt"
            )

    def test_absolute_path_outside_root_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                sandboxed_path("/etc/passwd", root)
            with self.assertRaises(ValueError):
                sandboxed_path(str(Path(tmp).parent / "outside.txt"), root)

    def test_absolute_path_inside_root_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(sandboxed_path(str(root / "ok.txt"), root), root / "ok.txt")

    def test_symlink_pointing_outside_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = Path(tmp).parent / "p12_sandbox_outside.txt"
            outside.write_text("outside", encoding="utf-8")
            try:
                (root / "link.txt").symlink_to(outside)
                with self.assertRaises(ValueError):
                    sandboxed_path("link.txt", root)
            finally:
                outside.unlink(missing_ok=True)

    def test_join_under_rejects_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "cues"
            base.mkdir()
            self.assertEqual(join_under(base, "cue_1.wav"), base / "cue_1.wav")
            with self.assertRaises(ValueError):
                join_under(base, "..", "escape.wav")


class TestClamps(unittest.TestCase):
    def test_clamp_dimension_bounds(self):
        self.assertEqual(clamp_dimension(100000, 1344), MAX_IMAGE_DIMENSION)
        self.assertEqual(clamp_dimension(10, 1344), MIN_IMAGE_DIMENSION)
        self.assertEqual(clamp_dimension(1024, 1344), 1024)
        self.assertEqual(clamp_dimension(0, 1344), MIN_IMAGE_DIMENSION)
        self.assertEqual(clamp_dimension(-5, 1344), MIN_IMAGE_DIMENSION)

    def test_clamp_dimension_garbage_falls_back_to_default(self):
        self.assertEqual(clamp_dimension("not-a-number", 1344), 1344)
        self.assertEqual(clamp_dimension(None, 768), 768)
        self.assertEqual(clamp_dimension(999999, 1344), MAX_IMAGE_DIMENSION)

    def test_clamp_sprite_grid_caps_sheet(self):
        # 64 cols x 512 cell would be a 32768 px canvas; the sheet cap (4096)
        # forces the cell down.
        cols, rows, cell = clamp_sprite_grid(64, 64, 512)
        self.assertEqual((cols, rows), (64, 64))
        self.assertLessEqual(cols * cell, 4096)
        self.assertLessEqual(rows * cell, 4096)
        self.assertEqual(clamp_sprite_grid(4, 2, 256), (4, 2, 256))
        self.assertEqual(clamp_sprite_grid(0, 0, 1), (1, 1, 8))

    def test_clamp_sfx_duration_bounds(self):
        self.assertEqual(clamp_sfx_duration(9999.0), 120.0)
        self.assertEqual(clamp_sfx_duration(0.0), 0.05)
        self.assertEqual(clamp_sfx_duration(0.25), 0.25)
        self.assertEqual(clamp_sfx_duration("junk"), 0.25)


class TestValidators(unittest.TestCase):
    def test_validate_http_url_rejects_file_scheme(self):
        for bad in ("file:///etc/passwd", "ftp://example.com/x", "http://", "not a url"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_http_url(bad)
        # A1: the public-URL pass case must not touch the live internet —
        # stub the resolver to return a public address for example.com.
        # The loopback case that used to pass here is now refused (A1);
        # its coverage moved to tests/test_ssrf_guard.py.
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
        with mock.patch("socket.getaddrinfo", return_value=public):
            self.assertEqual(
                validate_http_url("https://example.com/api"), "https://example.com/api"
            )
        with self.assertRaises(ValueError):
            validate_http_url("http://127.0.0.1:8188/prompt")

    def test_sanitize_cue_id_rejects_traversal(self):
        for bad in ("../escape", "a/b", "a\\b", "..", "", "cue id"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    sanitize_cue_id(bad)
        self.assertEqual(sanitize_cue_id("cue_01-ok.wav"), "cue_01-ok.wav")


if __name__ == "__main__":
    unittest.main()
