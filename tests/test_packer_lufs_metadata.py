"""R25 — record LUFS per packed cue (m14).

``tools/pack_audio_assets.py`` measures BS.1770-4 integrated loudness
(via the shared ``studio_service/loudness.py``, not a reimplementation)
before and after processing and records ``lufs_before`` / ``lufs_after``
on every manifest record. A cue may opt in to LUFS normalization with
``target_lufs_db``; the peak target stays the default unless opted in.
The values are documented against the -16 LUFS game SFX/VO target
(TCS handbook §7.3) in ``docs/AUDIO_STUDIO.md``.

Offline, stdlib unittest only. No network, no live services.
"""

import json
import math
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import pack_audio_assets  # noqa: E402

RATE = 44100

# The manifest record keys that predate R25 (see pack_audio_assets.main).
PRE_R25_RECORD_KEYS = {
    "id",
    "source",
    "target",
    "role",
    "bus",
    "loop",
    "sample_rate",
    "channels",
    "duration",
    "peak_db",
    "rms_db",
    "sha256_16",
    "license",
    "source_url",
}


def _write_wav(path: Path, samples: np.ndarray, rate: int = RATE) -> None:
    pcm = np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


def _sine(freq: float, seconds: float, rms_dbfs: float) -> np.ndarray:
    # Same fixture shape as tests/test_bs1770_loudness.py: a -23 dBFS
    # RMS 1 kHz sine reads -23.0 LUFS (EBU alignment).
    t = np.arange(int(RATE * seconds), dtype=np.float64) / RATE
    amp = 10.0 ** (rms_dbfs / 20.0) * math.sqrt(2.0)
    return (amp * np.sin(2.0 * math.pi * freq * t)).astype(np.float64)


class TestPackerLufsMetadata(unittest.TestCase):
    def _make_pack(self, tmp: Path, cues, wav_name="tone.wav", samples=None):
        src_dir = tmp / "src"
        src_dir.mkdir()
        if samples is None:
            samples = _sine(1000.0, 1.0, -23.0)
        _write_wav(src_dir / wav_name, samples)
        sheet = {
            "pack": "r25test",
            "source_dir": "src",
            "output_dir": "packed",
            "buses": [{"name": "SFX", "send": "Master", "volume_db": -3.0}],
            "cues": cues,
        }
        sheet_path = tmp / "cue_sheet.json"
        sheet_path.write_text(json.dumps(sheet), encoding="utf-8")
        return sheet_path

    def _run_packer(self, sheet_path: Path):
        argv = ["pack_audio_assets.py", "--cue-sheet", str(sheet_path)]
        with mock.patch.object(sys, "argv", argv):
            return pack_audio_assets.main()

    def _pack_one(self, tmp: Path, cue: dict, samples=None):
        sheet_path = self._make_pack(tmp, [cue], samples=samples)
        with (
            mock.patch.object(pack_audio_assets, "ROOT", tmp),
            mock.patch.object(
                pack_audio_assets, "LICENSES_MD_PATH", tmp / "THIRD_PARTY_LICENSES.md"
            ),
        ):
            self.assertEqual(self._run_packer(sheet_path), 0)
            manifest = json.loads((tmp / "packed" / "audio_manifest.json").read_text())
        self.assertEqual(len(manifest["cues"]), 1)
        return manifest["cues"][0]

    def _base_cue(self, **overrides):
        cue = {
            "id": "tone",
            "source": "tone.wav",
            "role": "sfx",
            "bus": "SFX",
            "license": "CC0-1.0",
            "source_url": "https://example.invalid/tone",
        }
        cue.update(overrides)
        return cue

    def test_manifest_carries_lufs_before_and_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._pack_one(Path(tmp), self._base_cue())
            # The -23 dBFS RMS 1 kHz source reads -23.0 LUFS.
            self.assertAlmostEqual(record["lufs_before"], -23.0, delta=1.0)
            # Peak normalization to the -1.5 dBFS default raises the
            # sine to about -4.5 LUFS (peak -3 dB RMS for a sine).
            self.assertAlmostEqual(record["lufs_after"], -4.5, delta=1.5)
            self.assertGreater(record["lufs_after"], record["lufs_before"])

    def test_manifest_shape_unchanged_except_new_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._pack_one(Path(tmp), self._base_cue())
            self.assertEqual(
                set(record),
                PRE_R25_RECORD_KEYS | {"lufs_before", "lufs_after"},
            )
            # No opt-in, no target key.
            self.assertNotIn("target_lufs_db", record)

    def test_target_lufs_db_opt_in_normalizes_to_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._pack_one(
                Path(tmp), self._base_cue(target_lufs_db=-16.0)
            )
            self.assertEqual(record["target_lufs_db"], -16.0)
            # The packed clip lands on the opted-in target, not on the
            # peak-normalized -4.5 LUFS of the default path.
            self.assertAlmostEqual(record["lufs_after"], -16.0, delta=1.0)
            self.assertAlmostEqual(record["lufs_before"], -23.0, delta=1.0)

    def test_silence_records_null_lufs(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._pack_one(
                Path(tmp),
                self._base_cue(),
                samples=np.zeros(RATE, dtype=np.float64),
            )
            self.assertIsNone(record["lufs_before"])
            self.assertIsNone(record["lufs_after"])
            # The manifest is valid JSON with nulls, not -Infinity.
            manifest_text = (Path(tmp) / "packed" / "audio_manifest.json").read_text()
            self.assertNotIn("Infinity", manifest_text)
            self.assertIn('"lufs_before": null', manifest_text)

    def test_docs_anchor_the_minus_16_lufs_target(self):
        # Track 4 amendment to R25: the per-cue LUFS values are
        # documented against the -16 LUFS game SFX/VO target, so a cue
        # at -16 LUFS reads as on-target rather than unanchored.
        docs = (ROOT / "docs" / "AUDIO_STUDIO.md").read_text(encoding="utf-8")
        self.assertIn("-16 LUFS", docs)
        self.assertIn("lufs_before", docs)
        self.assertIn("lufs_after", docs)
        self.assertIn("target_lufs_db", docs)


if __name__ == "__main__":
    unittest.main()
