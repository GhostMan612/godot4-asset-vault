"""Audio randomizer + bus layout tests (M14, M34).

M14: ``forge_audio_pack`` emits one AudioStreamRandomizer .tres per SFX
cue (``random_pitch = 1.12``) with the bus recorded in the manifest, and
the bus layout has Master at bus/0 plus a UI bus. An
AudioStreamRandomizer has no bus property of its own — the bus lives on
the AudioStreamPlayer — so the manifest is the routing record, and the
showcase already sets ``player.bus`` from the cue record.
M34: the headless Godot load of the layout + randomizers is NOT covered
here (no Godot on this VM) — it goes in the local-model spec.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.forge_pipeline import RANDOMIZER_PITCH, _write_audio_randomizer, forge_audio_pack
from tools.pack_audio_assets import write_bus_layout

OLD_FOUR = [
    {"name": "Music", "send": "Master", "volume_db": -6.0},
    {"name": "SFX", "send": "Master", "volume_db": -3.0},
    {"name": "VOX", "send": "Master", "volume_db": 0.0},
    {"name": "Ambience", "send": "Master", "volume_db": -9.0},
]


class TestBusLayout(unittest.TestCase):
    def test_master_inserted_at_bus_zero(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "layout.tres"
            write_bus_layout(out, OLD_FOUR)
            text = out.read_text(encoding="utf-8")
        self.assertIn('bus/0/name = &"Master"', text)
        self.assertIn('bus/0/send = &"Master"', text)
        self.assertIn('bus/1/name = &"Music"', text)
        self.assertIn('bus/4/name = &"Ambience"', text)

    def test_master_out_of_place_fails_loud(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "layout.tres"
            with self.assertRaises(ValueError):
                write_bus_layout(out, OLD_FOUR + [{"name": "Master", "send": "Master"}])

    def test_committed_layout_has_master_and_ui(self):
        text = (ROOT / "tacplanshooter/audio/packed/audio_bus_layout.tres").read_text(encoding="utf-8")
        self.assertIn('bus/0/name = &"Master"', text)
        self.assertIn('bus/5/name = &"UI"', text)
        sheet = json.loads((ROOT / "audio/cue_sheet.json").read_text(encoding="utf-8"))
        self.assertEqual([b["name"] for b in sheet["buses"]],
                         ["Master", "Music", "SFX", "VOX", "Ambience", "UI"])
        self.assertEqual({c["bus"] for c in sheet["cues"] if c["role"] == "ui"}, {"UI"})


class TestAudioRandomizer(unittest.TestCase):
    def test_randomizer_text_shape(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "ui_tap_randomizer.tres"
            _write_audio_randomizer(out, "../sfx/ui_tap.wav")
            text = out.read_text(encoding="utf-8")
        self.assertIn('type="AudioStreamRandomizer"', text.splitlines()[0])
        self.assertIn("random_pitch = 1.12", text)
        self.assertIn('path="../sfx/ui_tap.wav"', text)
        self.assertNotIn("res://", text)
        self.assertEqual(RANDOMIZER_PITCH, 1.12)

    def test_forge_audio_pack_emits_randomizers_offline(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            manifest = forge_audio_pack("self test", output_root=tmp,
                                        sfx_kinds=["tap"], bgm_tracks=["title_theme"])
            out_dir = Path(manifest["output_dir"])
            rand = out_dir / "resources" / "ui_tap_randomizer.tres"
            self.assertTrue(rand.is_file())
            text = rand.read_text(encoding="utf-8")
            self.assertIn("random_pitch = 1.12", text)
            self.assertIn('path="../sfx/ui_tap.wav"', text)
            self.assertEqual(manifest["sfx"][0]["bus"], "UI")
            self.assertEqual(manifest["bgm"][0]["bus"], "Music")
            self.assertEqual(len(manifest["randomizers"]), 1)
            self.assertEqual(manifest["randomizers"][0]["bus"], "UI")
            self.assertFalse(any(r["kind"] == "title_theme" for r in manifest["randomizers"]),
                             "BGM loops get no randomizer")


if __name__ == "__main__":
    unittest.main()
