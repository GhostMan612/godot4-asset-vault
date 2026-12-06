"""R21 — atomic JSON/text deliverables (m15, slice 2).

The shared helpers in ``studio_service.path_sandbox`` write the payload
to ``<stem>.tmp<suffix>`` next to the target and ``os.replace`` into
place only after the full payload is written (same shape as R20's
``write_wav_mono``). These tests prove, per deliverable:

- byte-identical output (same bytes as a direct write);
- a failure during the write, or at the replace, leaves a previous
  file at the target byte-identical and leaves no temp file behind;
- an interrupted pack leaves the previous ``audio_manifest.json``
  intact and no partial file at the target.

Offline, stdlib unittest only. No network, no live services.
"""

import json
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_tools  # noqa: E402
import pack_audio_assets  # noqa: E402
import sync_cc0_pbr_api  # noqa: E402
from studio_service import image_forge  # noqa: E402
from studio_service.path_sandbox import atomic_write_bytes, atomic_write_text  # noqa: E402


def _flaky_replace(name_substr: str):
    """os.replace that raises only for temp files whose name contains
    ``name_substr`` — a simulated crash at one deliverable's replace,
    while every other replace (e.g. the WAV writes) goes through."""
    real_replace = os.replace

    def flaky(src, dst):
        if name_substr in str(src):
            raise OSError(f"simulated crash replacing {src}")
        return real_replace(src, dst)

    return flaky


def _write_test_wav(path: Path, frames: int = 100, rate: int = 44100) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x10" * frames)


class TestAtomicHelpers(unittest.TestCase):
    def test_text_roundtrip_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sub" / "manifest.json"
            returned = atomic_write_text(target, '{"a": 1}\n')
            self.assertEqual(returned, target)
            self.assertEqual(target.read_bytes(), b'{"a": 1}\n')
            # A rewrite replaces the bytes exactly, with no temp left.
            atomic_write_text(target, '{"a": 2}\n')
            self.assertEqual(target.read_bytes(), b'{"a": 2}\n')
            self.assertEqual([p.name for p in Path(tmp).rglob("*") if ".tmp" in p.name], [])

    def test_bytes_roundtrip_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "payload.bin"
            atomic_write_bytes(target, b"\x00\x01\x02")
            self.assertEqual(target.read_bytes(), b"\x00\x01\x02")
            atomic_write_bytes(target, b"\xff")
            self.assertEqual(target.read_bytes(), b"\xff")
            self.assertEqual([p.name for p in Path(tmp).rglob("*") if ".tmp" in p.name], [])

    def test_suffixless_target_uses_dot_tmp(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "LICENSES"
            atomic_write_text(target, "text\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "text\n")
            self.assertFalse((Path(tmp) / "LICENSES.tmp").exists())

    def test_write_failure_leaves_previous_text_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "manifest.json"
            target.write_text("PREVIOUS\n", encoding="utf-8")
            with mock.patch.object(Path, "write_text", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    atomic_write_text(target, "NEW\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "PREVIOUS\n")
            self.assertFalse((Path(tmp) / "manifest.tmp.json").exists())

    def test_replace_failure_leaves_previous_text_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "manifest.json"
            target.write_text("PREVIOUS\n", encoding="utf-8")
            with mock.patch("os.replace", side_effect=OSError("crash at replace")):
                with self.assertRaises(OSError):
                    atomic_write_text(target, "NEW\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "PREVIOUS\n")
            self.assertFalse((Path(tmp) / "manifest.tmp.json").exists())

    def test_replace_failure_leaves_previous_bytes_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "payload.bin"
            target.write_bytes(b"PREVIOUS")
            with mock.patch("os.replace", side_effect=OSError("crash at replace")):
                with self.assertRaises(OSError):
                    atomic_write_bytes(target, b"NEW")
            self.assertEqual(target.read_bytes(), b"PREVIOUS")
            self.assertFalse((Path(tmp) / "payload.tmp.bin").exists())


class TestPackManifestAtomic(unittest.TestCase):
    def _make_pack(self, tmp: Path):
        src_dir = tmp / "src"
        src_dir.mkdir()
        _write_test_wav(src_dir / "click.wav")
        sheet = {
            "pack": "r21test",
            "source_dir": "src",
            "output_dir": "packed",
            "buses": [{"name": "SFX", "send": "Master", "volume_db": -3.0}],
            "cues": [
                {
                    "id": "click",
                    "source": "click.wav",
                    "role": "sfx",
                    "bus": "SFX",
                    "license": "CC0-1.0",
                    "source_url": "https://example.invalid/click",
                }
            ],
        }
        sheet_path = tmp / "cue_sheet.json"
        sheet_path.write_text(json.dumps(sheet), encoding="utf-8")
        return sheet_path

    def _run_packer(self, sheet_path: Path):
        argv = ["pack_audio_assets.py", "--cue-sheet", str(sheet_path)]
        with mock.patch.object(sys, "argv", argv):
            return pack_audio_assets.main()

    def test_interrupted_pack_leaves_previous_manifest_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            sheet_path = self._make_pack(tmp)
            out_dir = tmp / "packed"
            manifest_path = out_dir / "audio_manifest.json"
            with (
                mock.patch.object(pack_audio_assets, "ROOT", tmp),
                mock.patch.object(
                    pack_audio_assets, "LICENSES_MD_PATH", tmp / "THIRD_PARTY_LICENSES.md"
                ),
            ):
                self.assertEqual(self._run_packer(sheet_path), 0)
                previous = manifest_path.read_bytes()
                self.assertIn(b'"pack": "r21test"', previous)
                # The other deliverables landed too.
                self.assertTrue((out_dir / "audio_bus_layout.tres").exists())
                self.assertTrue((out_dir / "audio_cue_registry.gd").exists())
                self.assertIn(
                    "AUDIO_START",
                    (tmp / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8"),
                )
                # A crash exactly at the manifest replace: the pack
                # aborts, the previous manifest is byte-identical, and
                # no partial file sits at the target or beside it.
                with mock.patch("os.replace", new=_flaky_replace("audio_manifest")):
                    with self.assertRaises(OSError):
                        self._run_packer(sheet_path)
                self.assertEqual(manifest_path.read_bytes(), previous)
                self.assertFalse((out_dir / "audio_manifest.tmp.json").exists())
                # A fresh pack with no previous manifest leaves no
                # partial file at the target either.
                manifest_path.unlink()
                with mock.patch("os.replace", new=_flaky_replace("audio_manifest")):
                    with self.assertRaises(OSError):
                        self._run_packer(sheet_path)
                self.assertFalse(manifest_path.exists())
                self.assertFalse((out_dir / "audio_manifest.tmp.json").exists())

    def test_bus_layout_registry_and_licenses_are_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            licenses = tmp / "THIRD_PARTY_LICENSES.md"
            licenses.write_text(
                "# Third-Party Licenses\n\n<!-- AUDIO_START -->\nold\n<!-- AUDIO_END -->\n",
                encoding="utf-8",
            )
            with mock.patch.object(pack_audio_assets, "LICENSES_MD_PATH", licenses):
                record = {
                    "id": "click",
                    "role": "sfx",
                    "license": "CC0-1.0",
                    "source_url": "https://example.invalid/click",
                    "source": "src/click.wav",
                    "bus": "SFX",
                }
                pack_audio_assets.update_license_section([record])
                updated = licenses.read_text(encoding="utf-8")
                self.assertIn("CC0-1.0", updated)
                self.assertNotIn("\nold\n", updated)
                # A crash at the licenses replace leaves the previous
                # file byte-identical with no temp beside it.
                with mock.patch("os.replace", new=_flaky_replace("THIRD_PARTY_LICENSES")):
                    with self.assertRaises(OSError):
                        pack_audio_assets.update_license_section([record])
                self.assertEqual(licenses.read_text(encoding="utf-8"), updated)
                self.assertFalse((tmp / "THIRD_PARTY_LICENSES.tmp.md").exists())


class TestCueSheetAtomic(unittest.TestCase):
    def test_generate_cue_sheet_writes_atomically(self):
        with tempfile.TemporaryDirectory(prefix="r21_", dir=str(ROOT)) as tmp:
            tmp_path = Path(tmp)
            rel = tmp_path.relative_to(ROOT).as_posix()
            (tmp_path / "src").mkdir()
            (tmp_path / "src" / "ui_click.wav").write_bytes(b"RIFF fake")
            result = audio_studio_tools.generate_cue_sheet(
                {
                    "brief": "test",
                    "use_llm": False,
                    "pack": "r21test",
                    "source_dir": f"{rel}/src",
                    "output_dir": f"{rel}/out",
                    "cue_sheet_path": f"{rel}/out/cue_sheet.json",
                }
            )
            sheet_path = tmp_path / "out" / "cue_sheet.json"
            self.assertEqual(result["status"], "ok")
            sheet = json.loads(sheet_path.read_text(encoding="utf-8"))
            self.assertEqual(sheet["pack"], "r21test")
            self.assertEqual(sheet["cues"][0]["id"], "ui_click")
            # A crash at the replace leaves no sheet and no temp file.
            sheet_path.unlink()
            with mock.patch("os.replace", side_effect=OSError("crash at replace")):
                with self.assertRaises(OSError):
                    audio_studio_tools.generate_cue_sheet(
                        {
                            "brief": "test",
                            "use_llm": False,
                            "pack": "r21test",
                            "source_dir": f"{rel}/src",
                            "output_dir": f"{rel}/out",
                            "cue_sheet_path": f"{rel}/out/cue_sheet.json",
                        }
                    )
            self.assertFalse(sheet_path.exists())
            self.assertFalse((tmp_path / "out" / "cue_sheet.tmp.json").exists())


class TestWriteSafeFileAtomic(unittest.TestCase):
    def test_failed_write_leaves_previous_bytes_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = sync_cc0_pbr_api.write_safe_file(base, "data.bin", b"v1")
            self.assertEqual(target.read_bytes(), b"v1")
            with mock.patch("os.replace", new=_flaky_replace("data")):
                with self.assertRaises(OSError):
                    sync_cc0_pbr_api.write_safe_file(base, "data.bin", b"v2")
            self.assertEqual(target.read_bytes(), b"v1")
            self.assertFalse((base / "data.tmp.bin").exists())


class TestForgeManifestAtomic(unittest.TestCase):
    def test_forge_backgrounds_manifest_is_atomic(self):
        def fake_generate_image(*, seed, **_kwargs):
            return {"status": "ok", "seed": seed, "source": "stub"}

        with tempfile.TemporaryDirectory(prefix="r21_", dir=str(ROOT)) as tmp:
            with mock.patch.object(image_forge, "generate_image", fake_generate_image):
                result = image_forge.forge_backgrounds("brief", output_root=tmp, seed=7)
            manifest_path = Path(tmp) / "pack_manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "ok")
            self.assertEqual(len(manifest["backgrounds"]), 4)
            self.assertEqual(result["status"], "ok")
            # A crash at the replace leaves no manifest and no temp file.
            manifest_path.unlink()
            with (
                mock.patch.object(image_forge, "generate_image", fake_generate_image),
                mock.patch("os.replace", side_effect=OSError("crash at replace")),
            ):
                with self.assertRaises(OSError):
                    image_forge.forge_backgrounds("brief", output_root=tmp, seed=7)
            self.assertFalse(manifest_path.exists())
            self.assertFalse((Path(tmp) / "pack_manifest.tmp.json").exists())


if __name__ == "__main__":
    unittest.main()
