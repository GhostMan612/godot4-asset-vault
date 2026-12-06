"""T1 — seeded TPDF dither on 16-bit export (Pack 7 §7.3).

`write_wav_mono` is the vault's single 16-bit quantization choke
point (LUFS path, raw NumPy path, pure-Python fallback); every path
now adds seeded TPDF dither before quantizing. These tests prove,
per the T1 acceptance criteria:

- a 1 kHz sine at -60 dBFS shows a noise floor instead of harmonic
  quantization distortion (spectrum check, with an undithered
  control proving the test discriminates);
- a sub-LSB sine that truncates to silence renders with dither;
- LUFS values move by <0.05 LU versus undithered quantization of
  the same mastered signal;
- byte-identical output across two runs of the same input (raw and
  LUFS paths), and the NumPy and pure-Python noise generators agree
  exactly, so the fallback stays byte-identical to the NumPy path.

Offline, stdlib unittest only. No network, no live services.
"""

import math
import struct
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

from studio_service.image_utils import (  # noqa: E402
    _tpdf_noise,
    _tpdf_noise_np,
    write_wav_mono,
)
from studio_service.loudness import (  # noqa: E402
    apply_k_weighted_lufs_norm,
    integrated_loudness,
)

RATE = 44100


def _sine(freq: float, seconds: float, rms_dbfs: float) -> np.ndarray:
    t = np.arange(int(RATE * seconds), dtype=np.float64) / RATE
    amp = 10.0 ** (rms_dbfs / 20.0) * math.sqrt(2.0)
    return (amp * np.sin(2.0 * np.pi * freq * t)).astype(np.float64)


def _read_pcm(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float64)


def _harmonic_db(pcm: np.ndarray, fund_hz: int = 1000) -> dict[int, float]:
    spec = np.abs(np.fft.rfft(pcm))
    fund = spec[fund_hz]
    return {h: 20 * np.log10(spec[h] / fund) for h in (2000, 3000, 4000, 5000, 6000)}


class TestTpdfNoise(unittest.TestCase):
    def test_shape_is_triangular(self):
        # TPDF on (-1, 1): mean 0, variance 1/6, P(|d| < 0.5) = 0.75.
        d = np.array(_tpdf_noise(200000))
        self.assertAlmostEqual(float(d.mean()), 0.0, delta=0.01)
        self.assertAlmostEqual(float(d.var()), 1.0 / 6.0, delta=0.01)
        self.assertAlmostEqual(float(np.mean(np.abs(d) < 0.5)), 0.75, delta=0.02)
        self.assertGreater(float(d.min()), -1.0)
        self.assertLess(float(d.max()), 1.0)

    def test_numpy_and_pure_python_generators_agree_exactly(self):
        # The cross-path byte-identity guarantee rests on this: the
        # splitmix64 streams must agree bit-for-bit, including at a
        # nonzero chunk offset (long files are quantized in chunks).
        for n, start in ((0, 0), (1, 0), (1000, 0), (1000, 7), (100000, 123456)):
            np.testing.assert_array_equal(
                _tpdf_noise_np(n, start=start), np.array(_tpdf_noise(n, start=start))
            )


class TestDitherDeterminism(unittest.TestCase):
    def _sine(self):
        t = np.linspace(0, 0.1, int(RATE * 0.1), endpoint=False)
        return (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float64)

    def test_raw_path_byte_identical_across_runs(self):
        sine = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            write_wav_mono(a, sine, RATE)
            write_wav_mono(b, sine, RATE)
            self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_lufs_path_byte_identical_across_runs(self):
        sine = self._sine()
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            write_wav_mono(a, sine, RATE, target_lufs=-16.0)
            write_wav_mono(b, sine, RATE, target_lufs=-16.0)
            self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_different_inputs_differ(self):
        # The seed is fixed per call, not per file: the noise is a
        # function of the sample index, so different signals must
        # still produce different bytes.
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            write_wav_mono(a, self._sine(), RATE)
            write_wav_mono(b, -self._sine(), RATE)
            self.assertNotEqual(a.read_bytes(), b.read_bytes())


class TestDitherPresent(unittest.TestCase):
    def test_sub_lsb_sine_renders_instead_of_silence(self):
        # A 0.4-LSB-peak sine truncates to all zeros; with dither it
        # renders as ±1 LSB toggles tracking the sine.
        t = np.arange(int(RATE * 0.1), dtype=np.float64) / RATE
        tiny = (0.4 / 32767.0 * np.sin(2 * np.pi * 440.0 * t)).astype(np.float64)
        truncated = (np.clip(tiny, -1.0, 1.0) * 32767.0).astype(np.int16)
        self.assertEqual(int(np.count_nonzero(truncated)), 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "tiny.wav"
            write_wav_mono(out, tiny, RATE)
            pcm = _read_pcm(out)
        self.assertGreater(int(np.count_nonzero(pcm)), 0)
        self.assertEqual(sorted(set(pcm.tolist())), [-1.0, 0.0, 1.0])

    def test_dithered_differs_from_truncation_and_rounding(self):
        sine = _sine(440.0, 0.1, -6.0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s.wav"
            write_wav_mono(out, sine, RATE)
            dithered = _read_pcm(out)
        truncated = (np.clip(sine, -1.0, 1.0) * 32767.0).astype(np.int16)
        rounded = np.rint(np.clip(sine, -1.0, 1.0) * 32767.0).astype("<i2")
        self.assertFalse(np.array_equal(dithered, truncated.astype(np.float64)))
        self.assertFalse(np.array_equal(dithered, rounded.astype(np.float64)))

    def test_low_level_sine_shows_noise_floor_not_harmonics(self):
        # Plan acceptance: a 1 kHz sine at -60 dBFS quantized with
        # dither shows a noise floor instead of harmonic quantization
        # distortion. The undithered control proves the test
        # discriminates — its 3rd harmonic sits well above the -70 dB
        # line the dithered output stays under.
        sine = _sine(1000.0, 1.0, -60.0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "low.wav"
            write_wav_mono(out, sine, RATE)
            dithered = _read_pcm(out)
        rounded = np.rint(np.clip(sine, -1.0, 1.0) * 32767.0).astype("<i2")
        control = _harmonic_db(rounded.astype(np.float64))
        self.assertGreater(max(control.values()), -70.0)
        for harm, level in _harmonic_db(dithered).items():
            self.assertLess(level, -70.0, f"harmonic {harm} Hz at {level:.1f} dB")


class TestDitherLoudness(unittest.TestCase):
    def test_lufs_moves_less_than_005_lu(self):
        # Dither is -96 dBFS noise; quantizing the same mastered
        # signal with and without it must not move the measured LUFS
        # by more than 0.05 LU.
        mastered = apply_k_weighted_lufs_norm(_sine(1000.0, 2.0, -30.0), RATE, target_lufs=-16.0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "m.wav"
            write_wav_mono(out, mastered, RATE)
            dithered = _read_pcm(out) / 32767.0
        undithered = np.rint(np.clip(mastered, -1.0, 1.0) * 32767.0).astype(np.float64) / 32767.0
        loud_dithered = integrated_loudness(dithered, RATE)
        loud_plain = integrated_loudness(undithered, RATE)
        self.assertAlmostEqual(loud_dithered, -16.0, delta=0.5)
        self.assertLess(abs(loud_dithered - loud_plain), 0.05)


if __name__ == "__main__":
    unittest.main()
