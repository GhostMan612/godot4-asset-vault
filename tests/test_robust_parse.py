"""Tests for P29 (M26, M27): robust parsing of LLM-supplied values.

- ``_safe_int`` parses ints, int-like and float strings, clamps, and
  falls back to the default for "1080x1920", "1080px", None, lists.
- ``hex_to_rgb`` / ``is_valid_hex_color`` reject bad digits and
  non-strings, falling back to the default slate instead of raising.
- ``plan_assets`` and ``expand_brief_via_local_llm`` survive hostile
  LLM values ("1080x1920", "#GGGGGG") with defaults intact.
"""

import json
import unittest
from unittest import mock

from studio_service import android_apk_bundle as bundle
from studio_service import image_forge
from studio_service.foundry_config import FoundryConfig


class SafeIntTests(unittest.TestCase):
    def test_valid_values(self):
        self.assertEqual(bundle._safe_int(1080, 1080, 256, 2560), 1080)
        self.assertEqual(bundle._safe_int("1080", 1080, 256, 2560), 1080)
        self.assertEqual(bundle._safe_int("1080.0", 1080, 256, 2560), 1080)
        self.assertEqual(bundle._safe_int(100, 1080, 256, 2560), 256)
        self.assertEqual(bundle._safe_int(99999, 1080, 256, 2560), 2560)

    def test_hostile_values_fall_back(self):
        for bad in ("1080x1920", "1080px", None, [1080], {"w": 1080}, "", "abc"):
            self.assertEqual(
                bundle._safe_int(bad, 1080, 256, 2560), 1080, repr(bad)
            )


class HexValidationTests(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(bundle.is_valid_hex_color("#112233"))
        self.assertTrue(bundle.is_valid_hex_color("112233"))
        self.assertTrue(bundle.is_valid_hex_color("#aAbBcC"))
        self.assertEqual(bundle.hex_to_rgb("#112233"), (0x11, 0x22, 0x33))

    def test_invalid_fall_back(self):
        for bad in ("#GGGGGG", "#12345", "#1234567", "red", 0x112233, None, ""):
            self.assertFalse(bundle.is_valid_hex_color(bad), repr(bad))
            self.assertEqual(bundle.hex_to_rgb(bad), (28, 34, 48), repr(bad))


class HostileLlmPlanTests(unittest.TestCase):
    def test_plan_survives_hostile_dimensions(self):
        payload = json.dumps(
            {
                "backgrounds": [
                    {"name": "menu", "width": "1080x1920", "height": "1080px"}
                ],
                "sprites": [{"name": "rogue", "frames": "eight"}],
            }
        )
        with mock.patch.object(image_forge, "_ollama_chat", return_value=payload):
            plan = image_forge.plan_assets("brief", cfg=FoundryConfig())
        self.assertEqual(plan["backgrounds"][0]["width"], 1080)
        self.assertEqual(plan["backgrounds"][0]["height"], 1920)
        self.assertEqual(
            plan["sprites"][0]["frames"],
            image_forge.SPRITE_COLS * image_forge.SPRITE_ROWS,
        )
        self.assertTrue(plan["source"].startswith("ollama:"))

    def test_palette_rejects_bad_hex(self):
        payload = json.dumps(
            {"primary": "#GGGGGG", "accent": "#E6A23C", "tagline": "ok"}
        )
        with mock.patch.object(bundle, "_ollama_chat", return_value=payload):
            palette = bundle.expand_brief_via_local_llm("App", "tactical", "brief")
        self.assertEqual(palette["primary"], "#141824")
        self.assertEqual(palette["accent"], "#E6A23C")
        self.assertEqual(palette["tagline"], "ok")


if __name__ == "__main__":
    unittest.main()
