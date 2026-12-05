"""Tests for P35 (M42): unknown cue sources are dropped with a warning,
never remapped by index.

The old _sanitize_cues rewired an LLM-invented source filename to
``sources[idx % len(sources)]`` — whatever file sat at that index — so
a cue sheet could point at the wrong sound with no warning. Now the
cue is dropped, the drop is warned about, and generate_cue_sheet
reports the dropped sources in its result.
"""

import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_tools as tools  # noqa: E402


def _make_wavs(directory: Path, *names: str) -> None:
    for name in names:
        (directory / name).write_bytes(b"RIFF")


class TestSanitizeCues(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = Path(self.tmp.name) / "sfx"
        self.src.mkdir()
        _make_wavs(self.src, "ui_tap.wav", "boom.wav")

    def tearDown(self):
        self.tmp.cleanup()

    def test_unknown_source_dropped_not_remapped(self):
        raw = [
            {"id": "a", "source": "hallucinated.wav", "role": "sfx", "bus": "SFX"},
            {"id": "b", "source": "boom.wav", "role": "sfx", "bus": "SFX"},
        ]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            cues, dropped = tools._sanitize_cues(raw, self.src)
        # Only the real file survives; the invented one is gone, not
        # rewired to ui_tap.wav (index 0) or boom.wav (index 1).
        self.assertEqual([c["source"] for c in cues], ["boom.wav"])
        self.assertEqual(dropped, [{"id": "a", "source": "hallucinated.wav"}])
        self.assertEqual(len(caught), 1)
        self.assertIn("hallucinated.wav", str(caught[0].message))
        self.assertIn("not remapped", str(caught[0].message))

    def test_empty_source_dir_drops_everything(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        cues, dropped = tools._sanitize_cues(
            [{"id": "a", "source": "ui_tap.wav", "role": "sfx", "bus": "SFX"}], empty
        )
        self.assertEqual(cues, [])
        self.assertEqual(len(dropped), 1)

    def test_non_list_input_returns_empty(self):
        self.assertEqual(tools._sanitize_cues("nope", self.src), ([], []))
        self.assertEqual(tools._sanitize_cues(None, self.src), ([], []))

    def test_valid_cues_unchanged(self):
        raw = [
            {"id": "tap", "source": "ui_tap.wav", "role": "ui", "bus": "SFX",
             "target_peak_db": -3.0, "fade_ms": 2, "loop": False},
        ]
        cues, dropped = tools._sanitize_cues(raw, self.src)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0]["source"], "ui_tap.wav")
        self.assertEqual(cues[0]["role"], "ui")
        self.assertEqual(dropped, [])


class TestGenerateCueSheet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._root_patch = mock.patch.object(tools, "ROOT", self.root)
        self._root_patch.start()
        self.src = self.root / "sfx"
        self.src.mkdir()
        _make_wavs(self.src, "ui_tap.wav", "boom.wav")

    def tearDown(self):
        self._root_patch.stop()
        self.tmp.cleanup()

    def _llm_answer(self, cues):
        return json.dumps({"cues": cues})

    def test_llm_hallucination_dropped_and_reported(self):
        fake = self._llm_answer([
            {"id": "tap", "source": "ui_tap.wav", "role": "ui", "bus": "SFX"},
            {"id": "ghost", "source": "ghost_choir.wav", "role": "ambience", "bus": "Ambience"},
        ])
        with mock.patch.object(tools, "_ollama_generate", return_value=fake):
            result = tools.generate_cue_sheet({
                "brief": "tactical ui",
                "source_dir": "sfx",
                "output_dir": "packed",
                "use_llm": True,
            })
        self.assertTrue(result["llm_used"])
        self.assertEqual(result["dropped_sources"],
                         [{"id": "ghost", "source": "ghost_choir.wav"}])
        self.assertEqual([c["source"] for c in result["cue_sheet"]["cues"]],
                         ["ui_tap.wav"])
        # The sheet on disk contains only the real cue.
        on_disk = json.loads((self.root / "packed" / "cue_sheet.json").read_text())
        self.assertEqual([c["source"] for c in on_disk["cues"]], ["ui_tap.wav"])

    def test_all_hallucinated_falls_back_to_deterministic_sheet(self):
        fake = self._llm_answer([
            {"id": "ghost", "source": "ghost_choir.wav", "role": "ambience", "bus": "Ambience"},
        ])
        with mock.patch.object(tools, "_ollama_generate", return_value=fake):
            result = tools.generate_cue_sheet({
                "brief": "tactical ui",
                "source_dir": "sfx",
                "output_dir": "packed",
                "use_llm": True,
            })
        # Every LLM cue dropped -> llm_used False -> deterministic
        # rebuild from the real files on disk.
        self.assertFalse(result["llm_used"])
        self.assertEqual(len(result["dropped_sources"]), 1)
        self.assertEqual(
            sorted(c["source"] for c in result["cue_sheet"]["cues"]),
            ["boom.wav", "ui_tap.wav"],
        )


if __name__ == "__main__":
    unittest.main()
