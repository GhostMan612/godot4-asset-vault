"""R18 (m3): clamp steps/cfg and audio-pack list lengths.

- ``generate_image`` clamps ``steps`` to 1-150 and ``cfg_guidance`` to
  1.0-30.0, and reports the clamped values in its result dict.
- ``forge_audio_pack`` clamps ``sfx_kinds`` / ``bgm_tracks`` to their
  first 32 entries (silent clamp, matching the other ``path_sandbox``
  clamps — a 500-kind pack forges 32 kinds, it is not rejected).

Offline, stdlib unittest plus the forge modules. No live services.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.forge_pipeline import forge_audio_pack  # noqa: E402
from studio_service.image_forge import generate_image  # noqa: E402
from studio_service.path_sandbox import (  # noqa: E402
    MAX_AUDIO_PACK_ITEMS,
    MAX_CFG_GUIDANCE,
    MAX_DIFFUSION_STEPS,
    MIN_CFG_GUIDANCE,
    MIN_DIFFUSION_STEPS,
    clamp_cfg_guidance,
    clamp_diffusion_steps,
    clamp_pack_list,
)


class TestClampHelpers(unittest.TestCase):
    def test_clamp_diffusion_steps_bounds(self):
        self.assertEqual(MAX_DIFFUSION_STEPS, 150)
        self.assertEqual(MIN_DIFFUSION_STEPS, 1)
        self.assertEqual(clamp_diffusion_steps(100000, 24), 150)
        self.assertEqual(clamp_diffusion_steps(0, 24), 1)
        self.assertEqual(clamp_diffusion_steps(-7, 24), 1)
        self.assertEqual(clamp_diffusion_steps(24, 24), 24)
        self.assertEqual(clamp_diffusion_steps(150, 24), 150)

    def test_clamp_diffusion_steps_garbage_falls_back_to_default(self):
        self.assertEqual(clamp_diffusion_steps("not-a-number", 24), 24)
        self.assertEqual(clamp_diffusion_steps(None, 24), 24)

    def test_clamp_cfg_guidance_bounds(self):
        self.assertEqual(MAX_CFG_GUIDANCE, 30.0)
        self.assertEqual(MIN_CFG_GUIDANCE, 1.0)
        self.assertEqual(clamp_cfg_guidance(100.0, 6.5), 30.0)
        self.assertEqual(clamp_cfg_guidance(0.0, 6.5), 1.0)
        self.assertEqual(clamp_cfg_guidance(-3.0, 6.5), 1.0)
        self.assertEqual(clamp_cfg_guidance(6.5, 6.5), 6.5)
        self.assertEqual(clamp_cfg_guidance(30.0, 6.5), 30.0)

    def test_clamp_cfg_guidance_garbage_falls_back_to_default(self):
        self.assertEqual(clamp_cfg_guidance("junk", 6.5), 6.5)
        self.assertEqual(clamp_cfg_guidance(None, 6.5), 6.5)

    def test_clamp_pack_list_truncates_to_32(self):
        self.assertEqual(MAX_AUDIO_PACK_ITEMS, 32)
        kinds = [f"kind_{i:03d}" for i in range(500)]
        clamped = clamp_pack_list(kinds)
        self.assertEqual(len(clamped), 32)
        self.assertEqual(clamped, kinds[:32])
        self.assertEqual(clamp_pack_list(["tap", "swipe"]), ["tap", "swipe"])
        self.assertEqual(clamp_pack_list([]), [])
        self.assertEqual(clamp_pack_list(None), [])


class TestGenerateImageClamps(unittest.TestCase):
    def test_steps_100000_clamps_to_150(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "img.png"
            res = generate_image(
                "a hero", out, width=64, height=64,
                backend="procedural", steps=100000, cfg_guidance=100.0,
            )
            self.assertEqual(res["steps"], 150)
            self.assertEqual(res["cfg_guidance"], 30.0)
            self.assertTrue(out.exists())

    def test_steps_and_cfg_floor_clamps(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "img.png"
            res = generate_image(
                "a hero", out, width=64, height=64,
                backend="procedural", steps=0, cfg_guidance=0.0,
            )
            self.assertEqual(res["steps"], 1)
            self.assertEqual(res["cfg_guidance"], 1.0)

    def test_in_range_steps_and_cfg_pass_through(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "img.png"
            res = generate_image(
                "a hero", out, width=64, height=64,
                backend="procedural", steps=24, cfg_guidance=6.5,
            )
            self.assertEqual(res["steps"], 24)
            self.assertEqual(res["cfg_guidance"], 6.5)


class TestForgeAudioPackClamps(unittest.TestCase):
    def test_500_kind_pack_clamps_to_32_each(self):
        kinds = [f"kind_{i:03d}" for i in range(500)]
        tracks = [f"track_{i:03d}" for i in range(500)]
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            manifest = forge_audio_pack(
                "clamp test", output_root=tmp,
                sfx_kinds=kinds, bgm_tracks=tracks,
            )
            self.assertEqual(len(manifest["sfx"]), 32)
            self.assertEqual(len(manifest["bgm"]), 32)
            self.assertEqual(manifest["sfx_count"], 32)
            self.assertEqual(manifest["bgm_count"], 32)
            # The first 32 are kept, in order — silent truncation, not a
            # rejection or a reshuffle.
            self.assertEqual(
                [r["kind"] for r in manifest["sfx"]], kinds[:32]
            )
            self.assertEqual(
                [r["track_type"] for r in manifest["bgm"]], tracks[:32]
            )
            # The on-disk manifest agrees with the returned one.
            on_disk = json.loads(
                (Path(manifest["output_dir"]) / "pack_manifest.json")
                .read_text(encoding="utf-8")
            )
            self.assertEqual(len(on_disk["sfx"]), 32)
            self.assertEqual(len(on_disk["bgm"]), 32)

    def test_small_pack_unaffected(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            manifest = forge_audio_pack(
                "small test", output_root=tmp,
                sfx_kinds=["tap"], bgm_tracks=["title_theme"],
            )
            self.assertEqual(manifest["sfx_count"], 1)
            self.assertEqual(manifest["bgm_count"], 1)


if __name__ == "__main__":
    unittest.main()
