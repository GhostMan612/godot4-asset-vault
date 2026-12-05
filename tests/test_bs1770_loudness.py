"""Tests for P38 (M35, m30): loudness is real BS.1770-4, and peaks are
met by fading before normalizing.

- The K-weighting coefficients at 48 kHz reproduce the BS.1770-4
  Table 1 values exactly.
- A 1 kHz sine measures its RMS minus the 0.691 dB calibration; a
  10 kHz sine of the same RMS measures louder (shelf boost); silence
  gated out of a burst+silence signal does not drag the measurement
  down.
- The normalizer brings a sustained tone to the target LUFS with the
  peak under the -1 dBFS ceiling; silence passes through unchanged.
- process_cue fades BEFORE normalizing, so an attack-transient cue
  lands on its peak target (the old normalize-then-fade order left
  click at -3.63 vs a -3.0 target).
"""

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

from studio_service.loudness import (
    apply_k_weighted_lufs_norm,
    integrated_loudness,
    k_weighting_coeffs,
)
from tools.pack_audio_assets import process_cue
import audio_studio_tools as tools  # noqa: E402

RATE = 44100


def _sine(freq: float, seconds: float, rms_dbfs: float) -> np.ndarray:
    t = np.arange(int(RATE * seconds), dtype=np.float64) / RATE
    amp = 10.0 ** (rms_dbfs / 20.0) * math.sqrt(2.0)
    return (amp * np.sin(2.0 * math.pi * freq * t)).astype(np.float64)


def _dbfs_peak(x: np.ndarray) -> float:
    return 20.0 * math.log10(max(float(np.max(np.abs(x))), 1e-12))


class TestKWeightingCoeffs(unittest.TestCase):
    def test_matches_bs1770_table_at_48k(self):
        shelf_b, shelf_a, rlb_b, rlb_a = k_weighting_coeffs(48000)
        self.assertAlmostEqual(shelf_b[0], 1.53512485958697, places=9)
        self.assertAlmostEqual(shelf_b[1], -2.69169618940638, places=9)
        self.assertAlmostEqual(shelf_b[2], 1.19839281085285, places=9)
        self.assertAlmostEqual(shelf_a[1], -1.69065929318241, places=9)
        self.assertAlmostEqual(shelf_a[2], 0.73248077421585, places=9)
        self.assertEqual(rlb_b, (1.0, -2.0, 1.0))
        self.assertAlmostEqual(rlb_a[1], -1.99004745483398, places=9)
        self.assertAlmostEqual(rlb_a[2], 0.99007225036621, places=9)


class TestIntegratedLoudness(unittest.TestCase):
    def test_1khz_sine_measures_rms_minus_calibration(self):
        # -23 dBFS RMS sine at 1 kHz -> -23.0 LUFS. The K-weighting
        # shelf gives +0.691 dB at 1 kHz and the -0.691 calibration
        # offset cancels it exactly — that is what the offset is for
        # (EBU alignment: a -23 dBFS 1 kHz sine reads -23.0 LUFS).
        loud = integrated_loudness(_sine(1000.0, 2.0, -23.0), RATE)
        self.assertAlmostEqual(loud, -23.0, delta=0.5)

    def test_10khz_sine_measures_louder_than_1khz(self):
        low = integrated_loudness(_sine(1000.0, 2.0, -23.0), RATE)
        high = integrated_loudness(_sine(10000.0, 2.0, -23.0), RATE)
        self.assertGreater(high - low, 2.0)

    def test_silence_is_minus_inf(self):
        self.assertEqual(integrated_loudness(np.zeros(44100), RATE), float("-inf"))
        self.assertEqual(integrated_loudness(np.empty(0), RATE), float("-inf"))

    def test_gating_excludes_silence(self):
        burst = _sine(1000.0, 2.0, -23.0)
        padded = np.concatenate([burst, np.zeros(8 * RATE)])
        only_burst = integrated_loudness(burst, RATE)
        with_silence = integrated_loudness(padded, RATE)
        self.assertAlmostEqual(with_silence, only_burst, delta=0.5)


class TestNormalizer(unittest.TestCase):
    def test_sustained_tone_hits_target(self):
        sig = _sine(1000.0, 2.0, -30.0)
        out = apply_k_weighted_lufs_norm(sig, RATE, target_lufs=-16.0)
        self.assertAlmostEqual(integrated_loudness(out, RATE), -16.0, delta=0.5)
        self.assertLessEqual(_dbfs_peak(out), -1.0 + 0.05)

    def test_silence_passes_through(self):
        sig = np.zeros(4410)
        np.testing.assert_array_equal(apply_k_weighted_lufs_norm(sig, RATE), sig)

    def test_short_transient_respects_peak_ceiling(self):
        t = np.arange(int(RATE * 0.08), dtype=np.float64) / RATE
        click = np.sin(2.0 * math.pi * 880.0 * t) * np.exp(-t * 48.0)
        out = apply_k_weighted_lufs_norm(click, RATE, target_lufs=-16.0)
        self.assertLessEqual(_dbfs_peak(out), -1.0 + 0.05)


class TestFadeBeforeNormalize(unittest.TestCase):
    def _click(self) -> np.ndarray:
        # Attack transient: peak at sample 0, exponential decay.
        t = np.arange(int(RATE * 0.25), dtype=np.float64) / RATE
        return (np.sin(2.0 * math.pi * 880.0 * t) * np.exp(-t * 30.0)).astype(np.float32)

    def test_process_cue_hits_peak_target(self):
        out = process_cue(self._click(), RATE, target_peak_db=-3.0, fade_ms=2, loop=False)
        self.assertAlmostEqual(_dbfs_peak(out), -3.0, delta=0.3)

    def test_process_cue_loop_skips_fade(self):
        out = process_cue(self._click(), RATE, target_peak_db=-3.0, fade_ms=2, loop=True)
        self.assertAlmostEqual(_dbfs_peak(out), -3.0, delta=0.05)

    def test_master_audio_hits_lufs_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            with mock_root(tmp):
                src = tmp / "in.wav"
                _write_wav(src, _sine(1000.0, 2.0, -30.0))
                res = tools.master_audio({
                    "source_path": "in.wav",
                    "out_path": "out.wav",
                    "target_lufs_db": -16.0,
                    "target_peak_db": -1.5,
                    "fade_ms": 3,
                    "soft_clip": False,
                })
        self.assertEqual(res["status"], "ok")
        self.assertAlmostEqual(res["lufs_after"], -16.0, delta=1.0)
        self.assertLessEqual(res["peak_db"], -1.5 + 0.05)


def _write_wav(path: Path, samples: np.ndarray) -> None:
    pcm = np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())


class mock_root:
    """Patch audio_studio_tools.ROOT to a temp dir (its sandbox root)."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self._patch = mock.patch.object(tools, "ROOT", tmp)

    def __enter__(self):
        return self._patch.__enter__()

    def __exit__(self, *exc):
        return self._patch.__exit__(*exc)


if __name__ == "__main__":
    unittest.main()
