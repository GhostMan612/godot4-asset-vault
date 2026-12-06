"""Shared image helpers (m8/P43): one definition, imported everywhere.

Golden values below were captured from the pre-refactor code
(~/workspace/vault-wt/p43-goldens.json) and must be reproduced
byte-for-byte by the shared implementations — except the theme
normal map, where the old build_theme_packs algorithm (RGB avg,
strength 1.6) is intentionally replaced by the canonical L-channel
strength-2 form (the m8 drift).
"""

import hashlib
import io
import json
import sys
import tempfile
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from studio_service import image_utils as iu
from studio_service.image_utils import (
    atlas_texture_subresource,
    chroma_key_and_despill,
    db_to_linear,
    http_json,
    linear_to_db,
    normal_map_from_albedo,
    slugify,
    sobel_normal_and_spec,
    sprite_frame_item,
    sprite_frames_tres,
    write_wav_mono,
)

SLUG_CASES = ['Hello World!', '  spaced  out  ', '', '!!!', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'UPPER_snake-Case', 'tap']
SLUG_FORGE = ['hello_world', 'spaced_out', 'asset', 'asset', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'upper_snake_case', 'tap']
SLUG_APK = ['hello_world', 'spaced_out', 'android_app', 'android_app', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'upper_snake_case', 'tap']
SLUG_AUDIO = ['hello_world', 'spaced_out', 'audio', 'audio', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'upper_snake_case', 'tap']
CHROMA_PIXELS = [[0, 0, 0, 0], [0, 0, 0, 0], [10, 200, 30, 255], [0, 0, 0, 0], [100, 100, 100, 255], [0, 0, 0, 0], [30, 30, 30, 255], [0, 0, 0, 0], [0, 0, 0, 255], [255, 255, 255, 255], [0, 0, 0, 0], [10, 10, 10, 255], [0, 0, 0, 0], [0, 0, 0, 0], [90, 90, 200, 255], [0, 0, 0, 0]]
THEME_NORMAL_PIXELS = [[100, 76, 255, 255], [72, 76, 255, 255], [70, 76, 255, 255], [70, 78, 255, 255], [72, 76, 255, 255], [100, 76, 255, 255], [100, 24, 255, 255], [72, 24, 255, 255], [72, 24, 255, 255], [70, 26, 255, 255], [70, 26, 255, 255], [100, 24, 255, 255], [100, 26, 255, 255], [72, 24, 255, 255], [72, 24, 255, 255], [72, 24, 255, 255], [70, 26, 255, 255], [98, 26, 255, 255], [98, 26, 255, 255], [70, 26, 255, 255], [72, 24, 255, 255], [72, 24, 255, 255], [72, 24, 255, 255], [100, 26, 255, 255], [100, 24, 255, 255], [70, 26, 255, 255], [70, 26, 255, 255], [72, 24, 255, 255], [72, 24, 255, 255], [100, 24, 255, 255], [100, 76, 255, 255], [72, 76, 255, 255], [70, 78, 255, 255], [70, 76, 255, 255], [72, 76, 255, 255], [100, 76, 255, 255]]
SOBEL_DEFECT_PNG = ['ffe809a122dc2816', '564154db8a15e81f']
SOBEL_8DIR_PNG = ['b211c2a58f5cf66e', 'bb464d9d1a4636cb']
WAV_RAW_SHA = 'fa88155ffe12b227'
WAV_LUFS_SHA = 'ae62684a7a407725'
# T1 (Dec 2026): the WAV goldens above are the SEEDED-TPDF-dithered
# outputs. The pre-dither goldens were raw 0146e7241004f01c / lufs
# 69510b4615bdd9ff; dither changes every 16-bit frame by design, so
# the goldens were regenerated deliberately (same fixture, same
# writer) — not silently broken. Determinism still holds: identical
# input still yields identical bytes (see tests/test_wav_dither.py).
BOOTSTRAP_TRES = '[gd_resource type="SpriteFrames" load_steps=5 format=3]\n\n[ext_resource type="Texture2D" path="res://tacplanshooter/sprites/test_sheet.png" id="1_sheet"]\n\n[sub_resource type="AtlasTexture" id="AtlasTexture_0_0"]\natlas = ExtResource("1_sheet")\nregion = Rect2(0, 0, 64, 64)\n\n[sub_resource type="AtlasTexture" id="AtlasTexture_1_0"]\natlas = ExtResource("1_sheet")\nregion = Rect2(64, 0, 64, 64)\n\n[sub_resource type="AtlasTexture" id="AtlasTexture_2_0"]\natlas = ExtResource("1_sheet")\nregion = Rect2(128, 0, 64, 64)\n\n[resource]\nanimations = [{\n"frames": [{\n"duration": 1.0,\n"texture": SubResource("AtlasTexture_0_0")\n}, {\n"duration": 1.0,\n"texture": SubResource("AtlasTexture_1_0")\n}],\n"loop": true,\n"name": &"idle",\n"speed": 6.0\n}, {\n"frames": [{\n"duration": 1.0,\n"texture": SubResource("AtlasTexture_2_0")\n}],\n"loop": false,\n"name": &"aim",\n"speed": 6.0\n}]\n'
DEFECT_TRES_SHA = '076b4924181b2e6ef3a85a56e44db97cfdf51fa840907073deb22a607a802ddc'


def _png_sha(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return hashlib.sha256(buf.getvalue()).hexdigest()[:16]


class TestSlugify(unittest.TestCase):
    def test_each_caller_behaves_as_its_old_copy(self):
        self.assertEqual([slugify(c) for c in SLUG_CASES], SLUG_FORGE)
        self.assertEqual(
            [slugify(c, fallback="android_app") for c in SLUG_CASES], SLUG_APK
        )
        self.assertEqual(
            [slugify(c, fallback="audio", max_len=32) for c in SLUG_CASES],
            SLUG_AUDIO,
        )

    def test_empty_input_yields_fallback(self):
        self.assertEqual(slugify(""), "asset")
        self.assertEqual(slugify("!!!", fallback=""), "")


class TestChromaKey(unittest.TestCase):
    def test_magenta_removed_fringe_despilled(self):
        px = [
            (255, 0, 255, 255), (200, 30, 200, 255), (10, 200, 30, 255), (255, 0, 255, 255),
            (100, 100, 100, 255), (255, 0, 255, 255), (30, 30, 30, 255), (200, 30, 200, 255),
            (0, 0, 0, 255), (255, 255, 255, 255), (255, 0, 255, 255), (10, 10, 10, 255),
            (180, 60, 180, 255), (255, 0, 255, 255), (90, 90, 200, 255), (255, 0, 255, 255),
        ]
        img = Image.new("RGBA", (4, 4))
        img.putdata(px)
        self.assertEqual([list(p) for p in chroma_key_and_despill(img).getdata()], CHROMA_PIXELS)

    def test_three_former_copies_are_one_function(self):
        import tools.pack_8dir_sprite3d_atlas as p8
        import tools.pack_defect_anim_sheets as pd
        import tools.pack_pathfinder_god_pack as pf
        self.assertIs(pd.chroma_key_and_despill, iu.chroma_key_and_despill)
        self.assertIs(p8.chroma_key_and_despill, iu.chroma_key_and_despill)
        self.assertIs(pf.chroma_key_and_despill, iu.chroma_key_and_despill)


class TestNormalMaps(unittest.TestCase):
    def _gradient(self):
        grad = Image.new("RGB", (6, 6))
        grad.putdata([(x * 40, y * 40, (x + y) * 20) for y in range(6) for x in range(6)])
        return grad

    def test_theme_normal_map_matches_old_cc0_implementation(self):
        self.assertEqual(
            [list(p) for p in normal_map_from_albedo(self._gradient()).getdata()],
            THEME_NORMAL_PIXELS,
        )

    def test_one_strength_one_function_for_themes(self):
        self.assertEqual(iu.NORMAL_MAP_STRENGTH, 2.0)
        import tools.build_theme_packs as btp
        import tools.pack_cc0_themes as pcct
        self.assertIs(btp.normal_map_from_albedo, iu.normal_map_from_albedo)
        self.assertIs(pcct.normal_map_from_albedo, iu.normal_map_from_albedo)
        self.assertFalse(hasattr(btp, "normal_map"))
        self.assertFalse(hasattr(pcct, "normal_from_albedo"))

    def test_sobel_pair_reproduces_both_old_implementations(self):
        rgba = Image.new("RGBA", (5, 5))
        rgba.putdata(
            [(x * 50, y * 50, 128, 255 if (x + y) % 2 == 0 else 128) for y in range(5) for x in range(5)]
        )
        n1, s1 = sobel_normal_and_spec(rgba, strength=2.4, spec_power=1.35, spec_gain=1.4)
        self.assertEqual((_png_sha(n1), _png_sha(s1)), tuple(SOBEL_DEFECT_PNG))
        n2, s2 = sobel_normal_and_spec(rgba, strength=2.2, spec_power=1.3, spec_gain=1.45, roughness=True)
        self.assertEqual((_png_sha(n2), _png_sha(s2)), tuple(SOBEL_8DIR_PNG))


class TestHttpJson(unittest.TestCase):
    def test_get_and_post_against_local_server(self):
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self):
                body = json.dumps({"ok": True}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                seen["get_headers"] = dict(self.headers)
                self._send()

            def do_POST(self):
                seen["post_headers"] = dict(self.headers)
                seen["post_body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self._send()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            self.assertEqual(http_json(f"{base}/ping"), {"ok": True})
            self.assertEqual(http_json(f"{base}/echo", {"a": 1}), {"ok": True})
            self.assertEqual(seen["post_body"], {"a": 1})
            self.assertEqual(seen["post_headers"]["Content-Type"], "application/json")
            self.assertEqual(seen["post_headers"]["Accept"], "application/json")
        finally:
            server.shutdown()
            thread.join(timeout=5)


class TestDbHelpers(unittest.TestCase):
    def test_known_values_and_round_trip(self):
        self.assertEqual(db_to_linear(0.0), 1.0)
        self.assertEqual(db_to_linear(-20.0), 0.1)
        self.assertEqual(linear_to_db(1.0), 0.0)
        self.assertEqual(linear_to_db(0.0), -180.0)
        self.assertAlmostEqual(linear_to_db(db_to_linear(-6.0)), -6.0)

    def test_both_former_copies_are_one_function(self):
        import tools.audio_studio_tools as ast
        import tools.pack_audio_assets as paa
        self.assertIs(ast.db_to_linear, iu.db_to_linear)
        self.assertIs(ast.linear_to_db, iu.linear_to_db)
        self.assertIs(paa.db_to_linear, iu.db_to_linear)
        self.assertIs(paa.linear_to_db, iu.linear_to_db)


class TestWriteWavMono(unittest.TestCase):
    def _sine(self):
        sr = 44100
        t = np.linspace(0, 0.1, int(sr * 0.1), endpoint=False)
        return (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float64), sr

    def test_raw_path_matches_old_pack_audio_writer(self):
        sine, sr = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "raw.wav"
            write_wav_mono(out, sine, sr)
            self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest()[:16], WAV_RAW_SHA)

    def test_lufs_path_matches_old_apk_writer(self):
        sine, sr = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "lufs.wav"
            write_wav_mono(out, sine, sr, target_lufs=-16.0)
            self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest()[:16], WAV_LUFS_SHA)

    def test_list_input_and_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "list.wav"
            write_wav_mono(out, [0.1, -0.2, 0.3], 44100)
            with wave.open(str(out), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                frames = wf.readframes(3)
            import struct
            # T1: seeded TPDF dither moves each sample by at most 1 LSB
            # from its undithered value, so exact equality no longer
            # holds — assert within 1 LSB instead.
            got = list(struct.unpack("<3h", frames))
            for value, want in zip(got, [3277, -6553, 9830]):
                self.assertLessEqual(abs(value - want), 1)

    def test_stereo_raw_passthrough_lufs_rejects_stereo(self):
        stereo = np.zeros((4, 2), dtype=np.float64)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "stereo.wav"
            write_wav_mono(out, stereo, 44100)
            with wave.open(str(out), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
            with self.assertRaises(ValueError):
                write_wav_mono(Path(tmp) / "bad.wav", stereo, 44100, target_lufs=-16.0)

    def test_pure_python_fallback_matches_numpy_path(self):
        # The stdlib-only fallback (used when NumPy is absent, e.g. the
        # bootstrap CI job) must produce byte-identical frames.
        import random as _random
        from studio_service.image_utils import _wav_frames_pure_python

        rng = _random.Random(1234)
        mono = [rng.uniform(-1.5, 1.5) for _ in range(1000)]
        mono += [1.0, -1.0, 0.0, 0.5 / 32767.0, 1.5 / 32767.0, -0.5 / 32767.0]
        stereo = [[rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5)] for _ in range(500)]
        for samples in (mono, stereo):
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "np.wav"
                write_wav_mono(out, np.asarray(samples, dtype=np.float64), 44100)
                np_frames = out.read_bytes()
            frames, channels = _wav_frames_pure_python(samples)
            self.assertEqual(channels, 2 if samples is stereo else 1)
            # Compare just the frame payload (skip the 44-byte WAV header).
            self.assertEqual(np_frames[44:], frames)

    def test_failed_write_leaves_no_partial_file_and_keeps_previous(self):
        # R20: a kill mid-write must leave no partial file at the
        # target path, and a previous file there stays byte-identical.
        sine, sr = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "keep.wav"
            write_wav_mono(out, sine, sr)
            before = out.read_bytes()
            tmp_path = out.with_suffix(".tmp" + out.suffix)
            real_open = wave.open

            def _flaky_open(path, mode):
                wf = real_open(path, mode)
                if str(path) == str(tmp_path):
                    # Simulate a kill mid-write: a partial file is on
                    # disk, then the write dies.
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(44100)
                    wf.writeframes(b"\x00\x00" * 10)
                    wf.close()
                    raise RuntimeError("simulated kill mid-write")
                return wf

            with mock.patch.object(iu.wave, "open", side_effect=_flaky_open):
                with self.assertRaises(RuntimeError):
                    write_wav_mono(out, sine, sr)
            self.assertEqual(out.read_bytes(), before)
            self.assertFalse(tmp_path.exists())

    def test_failed_write_creates_no_target_file(self):
        # R20: with no previous file, a failed write leaves nothing
        # at the target path and no temp file behind.
        sine, sr = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new.wav"
            tmp_path = out.with_suffix(".tmp" + out.suffix)
            with mock.patch.object(
                iu.wave, "open", side_effect=RuntimeError("simulated kill")
            ):
                with self.assertRaises(RuntimeError):
                    write_wav_mono(out, sine, sr)
            self.assertFalse(out.exists())
            self.assertFalse(tmp_path.exists())

    def test_successful_write_leaves_no_temp_file(self):
        sine, sr = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ok.wav"
            write_wav_mono(out, sine, sr)
            self.assertTrue(out.exists())
            self.assertFalse(out.with_suffix(".tmp" + out.suffix).exists())

    def test_module_imports_and_writes_without_numpy_or_pillow(self):
        # The bootstrap CI job installs Pillow but not NumPy; the
        # module must still import and its stdlib helpers must work.
        import subprocess

        code = (
            "import sys; sys.modules['numpy'] = None; sys.modules['PIL'] = None; "
            "sys.modules['PIL.Image'] = None; "
            "from studio_service.image_utils import write_wav_mono, sprite_frames_tres, slugify; "
            "import tempfile, pathlib; "
            "p = pathlib.Path(tempfile.mkdtemp()) / 'x.wav'; "
            "write_wav_mono(p, [0.1, -0.2, 0.3], 44100); "
            "assert p.stat().st_size > 44; "
            "assert slugify('Hello World!') == 'hello_world'; "
            "assert 'SpriteFrames' in sprite_frames_tres('res://x.png', [('idle', [(0, 0)], 6.0, True)]); "
            "print('stdlib-only OK')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True, text=True, cwd=str(ROOT), timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("stdlib-only OK", proc.stdout)


class TestSpriteFrames(unittest.TestCase):
    def test_bootstrap_builder_byte_identical(self):
        anims = [("idle", [(0, 0), (1, 0)], 6.0, True), ("aim", [(2, 0)], 6.0, False)]
        self.assertEqual(
            sprite_frames_tres("res://tacplanshooter/sprites/test_sheet.png", anims),
            BOOTSTRAP_TRES,
        )

    def test_defect_emitter_byte_identical_and_structured(self):
        import tempfile as _tf
        import tools.pack_defect_anim_sheets as pd
        d = Path(_tf.mkdtemp())
        pd.write_sprite_frames(d, "characters", "archivist", 8.0, 10.0)
        text = (d / "archivist_sprite_frames.tres").read_text()
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), DEFECT_TRES_SHA)
        self.assertIn("AtlasTexture_1", text)
        self.assertIn("AtlasTexture_8", text)
        self.assertLess(text.index('&"attack"'), text.index('&"walk"'))
        self.assertIn('"speed": 10.0', text)
        self.assertIn('"speed": 8.0', text)

    def test_fragments(self):
        self.assertEqual(
            atlas_texture_subresource("AtlasTexture_1_2", (64, 128, 64, 64)),
            '[sub_resource type="AtlasTexture" id="AtlasTexture_1_2"]\n'
            'atlas = ExtResource("1_sheet")\n'
            "region = Rect2(64, 128, 64, 64)",
        )
        self.assertEqual(
            sprite_frame_item("AtlasTexture_3"),
            '{\n"duration": 1.0,\n"texture": SubResource("AtlasTexture_3")\n}',
        )


class TestNoDuplicateDefinitions(unittest.TestCase):
    def test_old_helpers_are_imports_not_redefinitions(self):
        import studio_service.image_forge as imf
        import tools.audio_studio_tools as ast
        import tools.local_image_backend as lib
        self.assertIs(imf.slugify, iu.slugify)
        self.assertIs(imf._http_json, iu.http_json)
        self.assertFalse(hasattr(ast, "_write_wav"))
        self.assertFalse(hasattr(ast, "_db_to_lin"))
        self.assertIs(lib._http_json, iu.http_json)

    def test_old_wav_writers_are_gone(self):
        import tools.bootstrap_vault as bv
        import tools.pack_audio_assets as paa
        self.assertFalse(hasattr(bv, "write_wav"))
        self.assertFalse(hasattr(paa, "write_wav"))


if __name__ == "__main__":
    unittest.main()
