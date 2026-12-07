"""R6 (M4): the MCP read paths are jailed.

``master_audio`` ``source_path`` and ``generate_cue_sheet`` ``source_dir``
used to be joined onto ROOT raw, so a ``..`` escape or an absolute
outside path was read before anything checked it. Both now go through
``sandboxed_read_path``: under ROOT, or under a directory on the read
allowlist (``VAULT_READ_ALLOWLIST``). The allowlist defaults to EMPTY —
decision D7 (is there any legitimate outside-vault cue dir?) is still
open; an empty allowlist is the hard-jail default, not a decision, and
no entry is invented here.

Offline, stdlib-only plus the tools under test. No live services.
"""

import math
import os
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

from studio_service.path_sandbox import read_allowlist, sandboxed_read_path  # noqa: E402
import audio_studio_tools as tools  # noqa: E402

RATE = 44100


def _sine(freq: float, seconds: float, rms_dbfs: float) -> np.ndarray:
    t = np.arange(int(RATE * seconds), dtype=np.float64) / RATE
    amp = 10.0 ** (rms_dbfs / 20.0) * math.sqrt(2.0)
    return (amp * np.sin(2.0 * math.pi * freq * t)).astype(np.float64)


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


class TestMasterAudioReadJail(unittest.TestCase):
    def test_dotdot_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock_root(Path(tmp)):
                with self.assertRaises(ValueError):
                    tools.master_audio({
                        "source_path": "../outside.wav",
                        "out_path": "out.wav",
                    })

    def test_absolute_outside_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with tempfile.TemporaryDirectory() as outside:
                victim = Path(outside) / "secret.wav"
                _write_wav(victim, _sine(1000.0, 0.5, -30.0))
                with mock_root(Path(tmp)):
                    with self.assertRaises(ValueError):
                        tools.master_audio({
                            "source_path": str(victim),
                            "out_path": "out.wav",
                        })

    def test_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with tempfile.TemporaryDirectory() as outside:
                victim = Path(outside) / "secret.wav"
                _write_wav(victim, _sine(1000.0, 0.5, -30.0))
                link = Path(tmp) / "link.wav"
                link.symlink_to(victim)
                with mock_root(Path(tmp)):
                    with self.assertRaises(ValueError):
                        tools.master_audio({
                            "source_path": "link.wav",
                            "out_path": "out.wav",
                        })

    def test_happy_path_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            with mock_root(tmp):
                src = tmp / "in.wav"
                _write_wav(src, _sine(1000.0, 1.0, -30.0))
                res = tools.master_audio({
                    "source_path": "in.wav",
                    "out_path": "out.wav",
                    "target_peak_db": -1.5,
                    "fade_ms": 3,
                    "soft_clip": False,
                })
            self.assertEqual(res["status"], "ok")
            self.assertTrue((tmp / "out.wav").exists())


class TestGenerateCueSheetReadJail(unittest.TestCase):
    def test_dotdot_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock_root(Path(tmp)):
                with self.assertRaises(ValueError):
                    tools.generate_cue_sheet({
                        "brief": "test",
                        "source_dir": "../../etc",
                        "use_llm": False,
                    })

    def test_absolute_outside_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with tempfile.TemporaryDirectory() as outside:
                with mock_root(Path(tmp)):
                    with self.assertRaises(ValueError):
                        tools.generate_cue_sheet({
                            "brief": "test",
                            "source_dir": str(outside),
                            "use_llm": False,
                        })

    def test_happy_path_lists_in_vault_wavs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            sfx = tmp / "sfx"
            sfx.mkdir()
            _write_wav(sfx / "a.wav", _sine(440.0, 0.2, -30.0))
            _write_wav(sfx / "ui_b.wav", _sine(880.0, 0.2, -30.0))
            with mock_root(tmp):
                res = tools.generate_cue_sheet({
                    "brief": "test",
                    "source_dir": "sfx",
                    "use_llm": False,
                })
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["cue_sheet"]["source_dir"], "sfx")
            self.assertEqual(
                [c["source"] for c in res["cue_sheet"]["cues"]],
                ["a.wav", "ui_b.wav"],
            )
            self.assertTrue((tmp / "vault" / "audio" / "packed" / "cue_sheet.json").exists())


class TestReadAllowlist(unittest.TestCase):
    def test_empty_by_default(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("VAULT_READ_ALLOWLIST", None)
            self.assertEqual(read_allowlist(), ())

    def test_relative_entries_ignored(self):
        with mock.patch.dict(os.environ, {"VAULT_READ_ALLOWLIST": "relative/dir"}):
            self.assertEqual(read_allowlist(), ())

    def test_listed_dir_permits_outside_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            with tempfile.TemporaryDirectory() as outside:
                victim = Path(outside) / "cue.wav"
                _write_wav(victim, _sine(1000.0, 0.5, -30.0))
                env = {"VAULT_READ_ALLOWLIST": str(outside)}
                with mock.patch.dict(os.environ, env):
                    # Helper level: the allowlisted file resolves.
                    self.assertEqual(
                        sandboxed_read_path(str(victim), Path(tmp)),
                        victim.resolve(),
                    )
                    # Tool level: master_audio reads the allowlisted file.
                    with mock_root(Path(tmp)):
                        res = tools.master_audio({
                            "source_path": str(victim),
                            "out_path": "out.wav",
                            "target_peak_db": -1.5,
                            "fade_ms": 0,
                            "soft_clip": False,
                        })
                self.assertEqual(res["status"], "ok")

    def test_unlisted_dir_still_blocked_with_allowlist_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            with tempfile.TemporaryDirectory() as allowed:
                with tempfile.TemporaryDirectory() as other:
                    env = {"VAULT_READ_ALLOWLIST": str(allowed)}
                    with mock.patch.dict(os.environ, env):
                        with self.assertRaises(ValueError):
                            sandboxed_read_path(str(Path(other) / "x.wav"), Path(tmp))


if __name__ == "__main__":
    unittest.main()
