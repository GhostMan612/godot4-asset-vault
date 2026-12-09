"""Tests for REA pass 2 §2.8 P1/P2/P4 + §2.10 L2/L3 + §2.9 P3: sprite
manifest animation tags + per-frame durations.

Pure data model, vault-native — no source copied (Pixelorama MIT/GDScript,
LibreSprite GPL-2.0, TexturePacker proprietary: ideas-only). The default
path must reproduce the old single `{slug}_move` output byte-identically.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import image_forge  # noqa: E402
from studio_service.foundry_config import FoundryConfig  # noqa: E402

PALETTE = {
    "primary": "#141824",
    "secondary": "#26324A",
    "accent": "#E6A23C",
    "highlight": "#4FD1C5",
}

# Golden default output, captured from main (28a6bbe) before this change:
# _sprite_frames_resource("sheet.png", "hero", 2, 2, 64, 6.0).
GOLDEN_DEFAULT_2X2 = (
    '[gd_resource type="SpriteFrames" load_steps=6 format=3]\n'
    "\n"
    '[ext_resource type="Texture2D" path="sheet.png" id="1_sheet"]\n'
    "\n"
    '[sub_resource type="AtlasTexture" id="AtlasTexture_0_0"]\n'
    'atlas = ExtResource("1_sheet")\n'
    "region = Rect2(0, 0, 64, 64)\n"
    "\n"
    '[sub_resource type="AtlasTexture" id="AtlasTexture_1_0"]\n'
    'atlas = ExtResource("1_sheet")\n'
    "region = Rect2(64, 0, 64, 64)\n"
    "\n"
    '[sub_resource type="AtlasTexture" id="AtlasTexture_0_1"]\n'
    'atlas = ExtResource("1_sheet")\n'
    "region = Rect2(0, 64, 64, 64)\n"
    "\n"
    '[sub_resource type="AtlasTexture" id="AtlasTexture_1_1"]\n'
    'atlas = ExtResource("1_sheet")\n'
    "region = Rect2(64, 64, 64, 64)\n"
    "\n"
    "[resource]\n"
    "animations = [{\n"
    '"frames": [\n'
    "{\n"
    '"duration": 1.0,\n'
    '"texture": SubResource("AtlasTexture_0_0")\n'
    "},\n"
    "{\n"
    '"duration": 1.0,\n'
    '"texture": SubResource("AtlasTexture_1_0")\n'
    "},\n"
    "{\n"
    '"duration": 1.0,\n'
    '"texture": SubResource("AtlasTexture_0_1")\n'
    "},\n"
    "{\n"
    '"duration": 1.0,\n'
    '"texture": SubResource("AtlasTexture_1_1")\n'
    "}\n"
    "],\n"
    '"loop": true,\n'
    '"name": &"hero_move",\n'
    '"speed": 6.0\n'
    "}]\n"
)


class DefaultOutputTests(unittest.TestCase):
    def test_default_tres_is_byte_identical(self):
        got = image_forge._sprite_frames_resource("sheet.png", "hero", 2, 2, 64, 6.0)
        self.assertEqual(got, GOLDEN_DEFAULT_2X2)

    def test_default_tag_record(self):
        records = image_forge.build_sprite_animations(None, 4, "hero_move")
        self.assertEqual(records, [
            {
                "name": "hero_move",
                "from": 1,
                "to": 4,
                "direction": "forward",
                "frames": [0, 1, 2, 3],
                "durations": [1.0, 1.0, 1.0, 1.0],
            }
        ])


class TagResolutionTests(unittest.TestCase):
    def test_tag_splitting(self):
        records = image_forge.build_sprite_animations(
            [
                {"name": "idle", "from": 1, "to": 2},
                {"name": "walk", "from": 3, "to": 4, "direction": "forward"},
            ],
            4,
            "hero_move",
        )
        self.assertEqual([r["name"] for r in records], ["idle", "walk"])
        self.assertEqual(records[0]["frames"], [0, 1])
        self.assertEqual(records[1]["frames"], [2, 3])

    def test_backward_reverses_frames(self):
        records = image_forge.build_sprite_animations(
            [{"name": "rewind", "from": 1, "to": 4, "direction": "backward"}],
            4,
            "hero_move",
        )
        self.assertEqual(records[0]["frames"], [3, 2, 1, 0])

    def test_ping_pong_appends_reversed_minus_endpoints(self):
        records = image_forge.build_sprite_animations(
            [{"name": "walk", "from": 1, "to": 4, "direction": "ping-pong"}],
            4,
            "hero_move",
        )
        self.assertEqual(records[0]["frames"], [0, 1, 2, 3, 2, 1])

    def test_ping_pong_single_frame_has_no_duplicate(self):
        records = image_forge.build_sprite_animations(
            [{"name": "idle", "from": 2, "to": 2, "direction": "ping-pong"}],
            4,
            "hero_move",
        )
        self.assertEqual(records[0]["frames"], [1])

    def test_ping_pong_two_frames(self):
        records = image_forge.build_sprite_animations(
            [{"name": "bob", "from": 1, "to": 2, "direction": "ping-pong"}],
            4,
            "hero_move",
        )
        self.assertEqual(records[0]["frames"], [0, 1])

    def test_per_frame_durations_follow_frames(self):
        records = image_forge.build_sprite_animations(
            [
                {
                    "name": "walk",
                    "from": 1,
                    "to": 3,
                    "direction": "ping-pong",
                    "durations": [2.0, 0.5, 1.0],
                }
            ],
            4,
            "hero_move",
        )
        # Frames [0,1,2,1]: durations follow the frame each entry points at.
        self.assertEqual(records[0]["durations"], [2.0, 0.5, 1.0, 0.5])

    def test_invalid_tags_rejected(self):
        bad = [
            [{"name": "x", "from": 3, "to": 2}],
            [{"name": "x", "from": 0, "to": 2}],
            [{"name": "x", "from": 1, "to": 5}],
            [{"name": "x", "from": 1, "to": 2, "direction": "sideways"}],
            [{"name": "x", "from": 1, "to": 2, "durations": [1.0]}],
            [{"name": "x", "from": 1, "to": 2, "durations": [1.0, 0.0]}],
            [{"name": "", "from": 1, "to": 2}],
            [{"name": 'ba"d', "from": 1, "to": 2}],
            [{"from": 1, "to": 2}],
            ["not-a-dict"],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                with self.assertRaises(ValueError):
                    image_forge.build_sprite_animations(tags, 4, "hero_move")


class TresEmissionTests(unittest.TestCase):
    def test_two_animations_in_tres(self):
        text = image_forge._sprite_frames_resource(
            "sheet.png",
            "hero",
            2,
            2,
            64,
            6.0,
            image_forge.build_sprite_animations(
                [
                    {"name": "idle", "from": 1, "to": 2},
                    {"name": "walk", "from": 3, "to": 4},
                ],
                4,
                "hero_move",
            ),
        )
        self.assertIn('"name": &"idle",', text)
        self.assertIn('"name": &"walk",', text)
        self.assertEqual(text.count('"speed": 6.0'), 2)
        # Each animation's frames reference only its own cells: split on
        # the frames blocks (the sub_resource declarations above list
        # every cell, so they must not be part of this check).
        blocks = text.split('"frames": [')[1:]
        self.assertEqual(len(blocks), 2)
        self.assertIn('AtlasTexture_1_0', blocks[0])
        self.assertNotIn('AtlasTexture_0_1', blocks[0])
        self.assertIn('AtlasTexture_0_1', blocks[1])
        self.assertNotIn('AtlasTexture_1_0', blocks[1])

    def test_durations_emitted_in_tres(self):
        text = image_forge._sprite_frames_resource(
            "sheet.png",
            "hero",
            2,
            2,
            64,
            6.0,
            image_forge.build_sprite_animations(
                [{"name": "walk", "from": 1, "to": 2, "durations": [2.0, 0.5]}],
                4,
                "hero_move",
            ),
        )
        self.assertIn('"duration": 2.0,', text)
        self.assertIn('"duration": 0.5,', text)

    def test_ping_pong_frames_in_tres(self):
        text = image_forge._sprite_frames_resource(
            "sheet.png",
            "hero",
            2,
            2,
            64,
            6.0,
            image_forge.build_sprite_animations(
                [{"name": "walk", "from": 1, "to": 4, "direction": "ping-pong"}],
                4,
                "hero_move",
            ),
        )
        # 6 frames: 0,0 / 1,0 / 0,1 / 1,1 / 0,1 / 1,0
        self.assertEqual(text.count('"texture": SubResource'), 6)
        self.assertEqual(
            [line for line in text.splitlines() if "AtlasTexture_" in line and "texture" in line],
            [
                '"texture": SubResource("AtlasTexture_0_0")',
                '"texture": SubResource("AtlasTexture_1_0")',
                '"texture": SubResource("AtlasTexture_0_1")',
                '"texture": SubResource("AtlasTexture_1_1")',
                '"texture": SubResource("AtlasTexture_0_1")',
                '"texture": SubResource("AtlasTexture_1_0")',
            ],
        )


class ManifestTests(unittest.TestCase):
    def _forge(self, **kwargs):
        tmp = tempfile.TemporaryDirectory(prefix=".test-stage-", dir=ROOT)
        out = Path(tmp.name) / "pack"
        kwargs.setdefault("brief", "a hero")
        kwargs.setdefault("name", "hero")
        kwargs.setdefault("output_root", out)
        kwargs.setdefault("cols", 2)
        kwargs.setdefault("rows", 2)
        kwargs.setdefault("cell", 64)
        kwargs.setdefault("backend", "procedural")
        kwargs.setdefault("seed", 7)
        kwargs.setdefault("palette", PALETTE)
        kwargs.setdefault("cfg", FoundryConfig())
        manifest = image_forge.forge_sprite_package(**kwargs)
        out_dir = Path(manifest["output_dir"])
        tres = (out_dir / "resources" / "hero_sprite_frames.tres").read_text()
        pack = json.loads((out_dir / "pack_manifest.json").read_text())
        tmp.cleanup()
        return manifest, tres, pack

    def test_default_manifest_has_single_animation(self):
        manifest, tres, _ = self._forge()
        self.assertEqual(manifest["animations"], [
            {
                "name": "hero_move",
                "from": 1,
                "to": 4,
                "direction": "forward",
                "frames": [0, 1, 2, 3],
                "durations": [1.0, 1.0, 1.0, 1.0],
            }
        ])
        self.assertIn('"name": &"hero_move",', tres)

    def test_custom_tags_in_manifest_and_tres(self):
        tags = [
            {"name": "idle", "from": 1, "to": 2, "durations": [2.0, 2.0]},
            {"name": "walk", "from": 3, "to": 4, "direction": "ping-pong"},
        ]
        manifest, tres, _ = self._forge(animations=tags)
        self.assertEqual([a["name"] for a in manifest["animations"]], ["idle", "walk"])
        # 2-frame ping-pong: reversed minus endpoints is empty, so [2, 3].
        self.assertEqual(manifest["animations"][1]["frames"], [2, 3])
        self.assertIn('"name": &"idle",', tres)
        self.assertIn('"name": &"walk",', tres)
        self.assertIn('"duration": 2.0,', tres)


if __name__ == "__main__":
    unittest.main()
