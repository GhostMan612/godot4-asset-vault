"""R19 (m16): cap ingested WAV size/duration in both WAV loaders.

- ``tools.audio_studio_tools._read_wav`` and
  ``tools.pack_audio_assets.load_wav`` refuse a WAV over
  ``MAX_INPUT_WAV_BYTES`` (200 MB) or ``MAX_INPUT_WAV_SECONDS``
  (600 s) with a clear ``ValueError`` BEFORE any NumPy allocation:
  the size check runs on ``os.path.getsize`` before ``wave.open``;
  the duration check runs on the header's frames/rate before
  ``readframes``.
- Normal cues — including a long-but-legal 5-minute file — load
  exactly as before.

Offline, stdlib unittest plus the two loaders. No live services.
"""

import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.path_sandbox import (  # noqa: E402
    MAX_INPUT_WAV_BYTES,
    MAX_INPUT_WAV_SECONDS,
    check_wav_input_duration,
    check_wav_input_size,
)
from tools.audio_studio_tools import _read_wav  # noqa: E402
from tools.pack_audio_assets import load_wav  # noqa: E402

LOADERS = (_read_wav, load_wav)


def _write_wav(path: Path, *, seconds: float, rate: int = 8000, channels: int = 1) -> Path:
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames * channels)
    return path


def _write_fake_oversized_header(path: Path, *, claimed_seconds: float, rate: int = 8000) -> Path:
    """A small file whose WAV header claims ``claimed_seconds`` of audio.

    Writes a valid 1 s WAV, then patches the data-chunk size (and the
    RIFF size) so ``wave`` reports ``claimed_seconds`` from the header
    while the file on disk stays ~16 KB. The duration check must refuse
    it without ever calling ``readframes``.
    """
    _write_wav(path, seconds=1, rate=rate)
    raw = bytearray(path.read_bytes())
    idx = raw.find(b"data")
    claimed_bytes = int(claimed_seconds * rate) * 2  # mono 16-bit
    raw[idx + 4:idx + 8] = struct.pack("<I", claimed_bytes)
    raw[4:8] = struct.pack("<I", 36 + claimed_bytes)
    path.write_bytes(bytes(raw))
    return path


class TestWavInputCaps(unittest.TestCase):
    def test_constants(self):
        # 200 MB, matching Pack 6's example max_filesize; 600 s = 10 min.
        self.assertEqual(MAX_INPUT_WAV_BYTES, 200 * 1024 * 1024)
        self.assertEqual(MAX_INPUT_WAV_SECONDS, 600.0)

    def test_oversized_file_refused_before_open(self):
        # Sparse file: getsize reports >200 MB, disk cost ~0. The file
        # is not a WAV at all, so a loader that opened it first would
        # raise wave.Error — the size-cap ValueError proves the getsize
        # check ran before wave.open.
        for loader in LOADERS:
            with self.subTest(loader=loader.__name__):
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "huge.wav"
                    with open(path, "wb") as fh:
                        fh.truncate(MAX_INPUT_WAV_BYTES + 1)
                    with self.assertRaisesRegex(ValueError, "MAX_INPUT_WAV_BYTES"):
                        loader(path)

    def test_fake_oversized_header_refused(self):
        # Header claims 3600 s; the file on disk is ~16 KB. Refused on
        # the header alone, before readframes / any NumPy allocation.
        for loader in LOADERS:
            with self.subTest(loader=loader.__name__):
                with tempfile.TemporaryDirectory() as tmp:
                    path = _write_fake_oversized_header(
                        Path(tmp) / "fake.wav", claimed_seconds=3600
                    )
                    with self.assertRaisesRegex(ValueError, "MAX_INPUT_WAV_SECONDS"):
                        loader(path)

    def test_long_but_legal_file_accepted(self):
        # 300 s at 8 kHz mono: 4.8 MB, half the duration cap, 1/40th
        # of the byte cap. Loads whole, with the right frame count.
        for loader in LOADERS:
            with self.subTest(loader=loader.__name__):
                with tempfile.TemporaryDirectory() as tmp:
                    path = _write_wav(Path(tmp) / "long.wav", seconds=300)
                    audio, rate, channels = loader(path)
                    self.assertEqual(rate, 8000)
                    self.assertEqual(channels, 1)
                    self.assertEqual(len(audio), 300 * 8000)

    def test_normal_short_cue_unaffected(self):
        for loader in LOADERS:
            with self.subTest(loader=loader.__name__):
                with tempfile.TemporaryDirectory() as tmp:
                    path = _write_wav(
                        Path(tmp) / "cue.wav", seconds=1, rate=44100, channels=2
                    )
                    audio, rate, channels = loader(path)
                    self.assertEqual((rate, channels), (44100, 2))
                    self.assertEqual(audio.shape, (44100, 2))

    def test_size_boundary_exactly_at_cap_passes_size_check(self):
        # Exactly MAX bytes: the size check passes (only strictly
        # greater refuses); wave.open then fails on the non-WAV
        # content, which is the pre-existing behaviour for junk input.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "exact.wav"
            with open(path, "wb") as fh:
                fh.truncate(MAX_INPUT_WAV_BYTES)
            with self.assertRaisesRegex(wave.Error, "file does not start with RIFF"):
                load_wav(path)

    def test_duration_helper_boundaries(self):
        check_wav_input_duration(600 * 8000, 8000, Path("x.wav"))  # exactly 600 s: ok
        with self.assertRaisesRegex(ValueError, "MAX_INPUT_WAV_SECONDS"):
            check_wav_input_duration(601 * 8000, 8000, Path("x.wav"))
        with self.assertRaisesRegex(ValueError, "invalid sample rate"):
            check_wav_input_duration(100, 0, Path("x.wav"))

    def test_size_helper_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.wav"
            with open(path, "wb") as fh:
                fh.truncate(MAX_INPUT_WAV_BYTES)
            check_wav_input_size(path)  # exactly at cap: ok
            with open(path, "wb") as fh:
                fh.truncate(MAX_INPUT_WAV_BYTES + 1)
            with self.assertRaisesRegex(ValueError, "MAX_INPUT_WAV_BYTES"):
                check_wav_input_size(path)


if __name__ == "__main__":
    unittest.main()
