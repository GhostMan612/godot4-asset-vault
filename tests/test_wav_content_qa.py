"""R27 — content QA in `verify_assets` (m18).

`Verifier.check_wavs` runs NumPy content checks on vault-owned 16-bit
WAVs (silence, clipping, DC offset, integrated LUFS via the shared
`studio_service/loudness.py`); each failure carries its own code
(WAV_SILENT / WAV_CLIPPED / WAV_DC_OFFSET / WAV_LUFS). Vendored audio
stays parse-only, like the format rule.

Offline, stdlib unittest only. No network, no live services.
"""

import math
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import verify_assets  # noqa: E402

RATE = 44100


def _write_wav(path: Path, samples: np.ndarray, rate: int = RATE,
               channels: int = 1, sampwidth: int = 2) -> None:
    if sampwidth == 2:
        pcm = np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    elif sampwidth == 1:
        pcm = np.rint((np.clip(samples, -1.0, 1.0) + 1.0) * 127.5).astype("u1")
    else:  # pragma: no cover - only 1/2 widths are exercised
        raise ValueError(sampwidth)
    if channels > 1:
        pcm = np.tile(pcm[:, None], (1, channels))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


def _sine(freq: float, seconds: float, rms_dbfs: float) -> np.ndarray:
    # Same fixture shape as tests/test_bs1770_loudness.py: a -23 dBFS
    # RMS 1 kHz sine reads -23.0 LUFS (EBU alignment).
    t = np.arange(int(RATE * seconds), dtype=np.float64) / RATE
    amp = 10.0 ** (rms_dbfs / 20.0) * math.sqrt(2.0)
    return (amp * np.sin(2.0 * math.pi * freq * t)).astype(np.float64)


def _kinds(root: Path):
    v = verify_assets.Verifier(root)
    v.check_wavs()
    return sorted(f[0] for f in v.findings), v.findings


class TestWavContentQa(unittest.TestCase):
    def _tmp_root_with(self, name: str, samples, **kwargs) -> Path:
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        # Vault-owned location: content QA applies (unlike vendor/).
        audio = root / "audio"
        audio.mkdir()
        _write_wav(audio / name, samples, **kwargs)
        return root

    def test_good_wav_passes(self):
        root = self._tmp_root_with("good.wav", _sine(1000.0, 1.0, -23.0))
        kinds, findings = _kinds(root)
        self.assertEqual(kinds, [], f"unexpected findings: {findings}")

    def test_silent_wav_fails_with_distinct_code(self):
        root = self._tmp_root_with(
            "silent.wav", np.zeros(int(RATE * 1.0))
        )
        kinds, findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_SILENT"])
        self.assertIn("peak == 0", findings[0][3])

    def test_empty_wav_is_silence(self):
        root = self._tmp_root_with("empty.wav", np.zeros(0))
        kinds, _findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_SILENT"])

    def test_clipped_wav_fails_with_distinct_code(self):
        # 5% of samples pinned at full scale: above the 1% threshold,
        # but the burst energy keeps integrated loudness in band
        # (-9.7 LUFS), so WAV_CLIPPED is the only finding. The pinned
        # samples alternate sign so the fixture carries no DC offset.
        samples = _sine(1000.0, 1.0, -23.0)
        pinned = samples[::20]
        pinned[:] = np.where(np.arange(pinned.size) % 2 == 0, 1.0, -1.0)
        root = self._tmp_root_with("clipped.wav", samples)
        kinds, findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_CLIPPED"])
        self.assertIn("5.00%", findings[0][3])

    def test_dc_offset_wav_fails_with_distinct_code(self):
        # +0.1 DC offset (10% of full scale, threshold 2%); the RLB
        # high-pass in the K-weighting removes DC, so loudness stays
        # in band and WAV_DC_OFFSET is the only finding.
        root = self._tmp_root_with(
            "dc.wav", _sine(1000.0, 1.0, -23.0) + 0.1
        )
        kinds, findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_DC_OFFSET"])
        self.assertIn("10.00%", findings[0][3])

    def test_quiet_wav_fails_lufs(self):
        # -45 dBFS RMS sine reads -45.0 LUFS: below the -36 LUFS floor.
        root = self._tmp_root_with("quiet.wav", _sine(1000.0, 1.0, -45.0))
        kinds, findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_LUFS"])
        self.assertIn("-45.0 LUFS", findings[0][3])

    def test_loud_wav_fails_lufs(self):
        # -4.5 dBFS RMS sine reads -4.5 LUFS: above the -6 LUFS ceiling.
        # (A -3 dBFS sine would clip at full scale and also trip
        # WAV_CLIPPED, so the loud fixture stays below the clip point.)
        root = self._tmp_root_with("loud.wav", _sine(1000.0, 1.0, -4.5))
        kinds, findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_LUFS"])
        self.assertIn("-4.5 LUFS", findings[0][3])

    def test_content_qa_runs_despite_format_failure(self):
        # Stereo 48 kHz is a WAV_FORMAT failure, but a silent one still
        # gets WAV_SILENT too: content QA is not gated on the format.
        root = self._tmp_root_with(
            "bad_format.wav", np.zeros(int(RATE * 1.0)),
            rate=48000, channels=2,
        )
        kinds, _findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_FORMAT", "WAV_SILENT"])

    def test_non_16bit_wav_skips_content_qa(self):
        # 8-bit audio cannot be decoded as int16 here; it is already a
        # WAV_FORMAT failure, so no content code is reported for it.
        root = self._tmp_root_with(
            "eight_bit.wav", np.zeros(int(RATE * 1.0)), sampwidth=1
        )
        kinds, _findings = _kinds(root)
        self.assertEqual(kinds, ["WAV_FORMAT"])

    def test_vendor_wav_exempt_from_content_qa(self):
        # Vendored audio ships as-is: a silent stereo vendor WAV is
        # parse-only, like the format rule (see module docstring).
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            vendor = root / "vendor" / "pack"
            vendor.mkdir(parents=True)
            _write_wav(vendor / "silent.wav", np.zeros(int(RATE * 1.0)),
                       channels=2)
            kinds, findings = _kinds(root)
            self.assertEqual(kinds, [], f"unexpected findings: {findings}")

    def test_all_repo_wavs_still_pass(self):
        # The 16 vault-owned WAVs (content-checked) plus the 38 vendored
        # ones (parse-only): zero findings on main.
        kinds, findings = _kinds(ROOT)
        self.assertEqual(kinds, [], f"unexpected findings: {findings}")


if __name__ == "__main__":
    unittest.main()
