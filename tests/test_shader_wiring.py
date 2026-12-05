"""Shader wiring tests (M16, m5).

Positive pins: every .gdshader in the repo has a ShaderMaterial .tres
(or scene/script) referencing it, fog_of_war's material sets noise_tex
to the real fog_noise_256.png, and the atmosphere shader samples
TEXTURE and preserves alpha (m5 — the old version never sampled
TEXTURE and output alpha=vig, 0 at the center, erasing the sprite).
Negative control: the verifier gate catches an orphan shader and a fog
material without noise_tex on a synthetic tree.
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

sys.path.insert(0, str(ROOT / "tools"))
import verify_assets


class TestShaderWiring(unittest.TestCase):
    def test_every_shader_referenced(self):
        v = verify_assets.Verifier(ROOT)
        v.check_shader_wiring()
        kinds = [f[0] for f in v.findings]
        self.assertEqual(kinds, [], f"shader wiring findings: {v.findings}")

    def test_fog_noise_texture_wired(self):
        mat = ROOT / "tacplanshooter/materials/tactical_fog_of_war_material.tres"
        text = mat.read_text(encoding="utf-8")
        self.assertIn("shader_parameter/noise_tex", text)
        self.assertIn("../textures/fog_noise_256.png", text)
        self.assertTrue((ROOT / "tacplanshooter/textures/fog_noise_256.png").is_file())

    def test_atmosphere_samples_texture(self):
        text = (ROOT / "tacplanshooter_hd/shaders/tactical_25d_atmosphere.gdshader").read_text(
            encoding="utf-8"
        )
        self.assertIn("texture(TEXTURE, UV)", text)
        self.assertIn("mix(base.rgb, tint_color.rgb, vig)", text)
        self.assertIn("base.a", text)
        # The old line is quoted in a comment explaining the fix; check
        # the code lines only.
        code = "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))
        self.assertNotIn("COLOR = vec4(tint_color.rgb, vig)", code)

    def test_gate_catches_orphan_and_unset_noise(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            (root / "shaders").mkdir()
            (root / "materials").mkdir()
            (root / "shaders" / "orphan.gdshader").write_text("shader_type canvas_item;\n")
            (root / "shaders" / "tactical_fog_of_war.gdshader").write_text(
                "shader_type canvas_item;\nuniform sampler2D noise_tex : repeat_enable;\n"
            )
            (root / "materials" / "fog_material.tres").write_text(
                '[gd_resource type="ShaderMaterial" load_steps=2 format=3]\n\n'
                '[ext_resource type="Shader" path="../shaders/tactical_fog_of_war.gdshader" id="1_shader"]\n\n'
                "[resource]\nshader = ExtResource(\"1_shader\")\n"
            )
            v = verify_assets.Verifier(root)
            v.check_shader_wiring()
            kinds = sorted(f[0] for f in v.findings)
            self.assertEqual(kinds, ["SHADER_WIRING", "SHADER_WIRING"])
            self.assertTrue(any("orphan" in f[1] for f in v.findings))
            self.assertTrue(any("noise_tex" in f[3] for f in v.findings))


if __name__ == "__main__":
    unittest.main()
