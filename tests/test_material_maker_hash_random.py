"""Tests for REA pass 2, Material Maker §2.6 P3: deterministic hash-random
core — GLSL lifted verbatim + NumPy port in studio_service/image_forge.py.

Source: RodZill4/material-maker, shader_functions.tres, MIT, pinned commit
8ab66fa760e241a125cfcacf54a204778d349f51.
"""

import hashlib
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import image_forge  # noqa: E402

GLSL_PATH = ROOT / "studio_service" / "material_maker_shader_functions.glsl"

# Exact GLSL lines from the lifted file — the test pins the verbatim copy,
# so an accidental edit to the copied shader text fails loudly.
EXPECTED_GLSL_LINES = (
    "float rand(vec2 x) {",
    "    return fract(cos(mod(dot(x, vec2(13.9898, 8.141)), 3.14)) * 43758.5);",
    "}",
    "vec3 rand3(vec2 x) {",
    "float param_rnd(float minimum, float maximum, float seed) {",
    "\treturn minimum+(maximum-minimum)*rand(vec2(seed));",
    "}",
    "float param_rndi(float minimum, float maximum, float seed) {",
    "\treturn floor(param_rnd(minimum, maximum + 1.0, seed));",
    "}",
)


class GlslCopyTests(unittest.TestCase):
    def test_glsl_file_exists_with_attribution(self):
        text = GLSL_PATH.read_text(encoding="utf-8")
        self.assertIn("RodZill4/material-maker", text)
        self.assertIn("8ab66fa760e241a125cfcacf54a204778d349f51", text)
        self.assertIn("Rodolphe Suescun", text)
        self.assertIn("MIT", text)
        for line in EXPECTED_GLSL_LINES:
            self.assertIn(line, text)

    def test_glsl_covers_all_functions(self):
        text = GLSL_PATH.read_text(encoding="utf-8")
        for name in ("dot2", "rand", "rand2", "rand3", "rand3_4d", "rgb2hsv", "hsv2rgb", "param_rnd", "param_rndi"):
            self.assertIn(name, text)


class HashRandomTests(unittest.TestCase):
    def test_rand_matches_glsl_formula(self):
        # Independent hand-computation of the GLSL formula for (1, 2).
        dot = 1 * 13.9898 + 2 * 8.141
        expected = (math.cos(dot % 3.14) * 43758.5) % 1.0
        self.assertAlmostEqual(float(image_forge.mm_rand(1, 2)), expected, places=12)

    def test_rand_deterministic_and_seed_sensitive(self):
        self.assertEqual(float(image_forge.mm_rand(3, 4)), float(image_forge.mm_rand(3, 4)))
        self.assertNotEqual(float(image_forge.mm_rand(3, 4)), float(image_forge.mm_rand(3, 5)))
        self.assertNotEqual(float(image_forge.mm_rand(3, 4)), float(image_forge.mm_rand(4, 4)))

    def test_rand_in_unit_interval(self):
        vals = image_forge.mm_rand(np.arange(20), np.arange(20) * 0.7)
        self.assertTrue(np.all(vals >= 0.0))
        self.assertTrue(np.all(vals < 1.0))

    def test_rand3_shape_and_range(self):
        v = image_forge.mm_rand3(7, 11)
        self.assertEqual(v.shape, (3,))
        self.assertTrue(np.all(v >= 0.0))
        self.assertTrue(np.all(v < 1.0))
        # The three components are three different hashes, not one repeated.
        self.assertEqual(len(set(float(c) for c in v)), 3)
        # Deterministic, and vectorised over arrays.
        grid = image_forge.mm_rand3(np.array([1, 2]), np.array([3, 4]))
        self.assertEqual(grid.shape, (2, 3))
        np.testing.assert_array_equal(grid[0], image_forge.mm_rand3(1, 3))

    def test_param_rnd_scales_rand(self):
        for seed in (0, 1, 42, 123456):
            expected = 10.0 + (20.0 - 10.0) * float(image_forge.mm_rand(seed, seed))
            self.assertAlmostEqual(image_forge.mm_param_rnd(10.0, 20.0, seed), expected, places=12)
            self.assertGreaterEqual(image_forge.mm_param_rnd(10.0, 20.0, seed), 10.0)
            self.assertLess(image_forge.mm_param_rnd(10.0, 20.0, seed), 20.0)

    def test_param_rndi_is_integer_in_range(self):
        for seed in range(20):
            v = image_forge.mm_param_rndi(2, 5, seed)
            self.assertIsInstance(v, int)
            self.assertGreaterEqual(v, 2)
            self.assertLessEqual(v, 5)


class ProceduralImageTests(unittest.TestCase):
    def _render(self, seed):
        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "proc.png"
        image_forge._procedural_image("a hero", path, 256, 256, seed, None, True)
        data = path.read_bytes()
        tmp.cleanup()
        return data

    def test_same_seed_same_pixels(self):
        a = self._render(42)
        b = self._render(42)
        self.assertEqual(hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest())

    def test_different_seed_different_pixels(self):
        self.assertNotEqual(
            hashlib.sha256(self._render(42)).hexdigest(),
            hashlib.sha256(self._render(43)).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
