"""Tests for L1: JSON schemas enforced at the sampler on both LLM JSON paths.

- ``_ollama_generate`` (cue-sheet path) passes the cue-sheet schema
  as Ollama ``format`` (a full schema object, not just ``"json"``).
- ``_ollama_chat`` with ``json_mode=True`` and a schema passes
  ``response_format: {"type": "json_schema", "json_schema": {"name":
  ..., "strict": true, "schema": {...}, "additionalProperties":
  false}}``; without a schema it keeps the legacy ``json_object``
  form, and plain mode sends no ``response_format`` (the SVG call
  site wants free text).
- Both call sites send their schema: palette
  (``expand_brief_via_local_llm``), forge plan (``plan_assets``),
  cue sheet (``generate_cue_sheet``).
- M28 is unchanged: a mock Ollama returning valid-JSON-wrong-shape
  is still caught by the strict post-parse / per-field validators
  and falls back to deterministic output — the schema is the first
  gate, not the only gate.
- R23 amendment: the golden fixture's mock LLM outputs
  (``tests/golden/forge_plan_cases.jsonl``, reused, not rebuilt)
  are schema-conformant against the L1 schemas, and a deliberately
  wrong-shape mock fails validation the same way a live model
  would fall back.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from studio_service import android_apk_bundle as bundle
from studio_service import image_forge
from studio_service.foundry_config import FoundryConfig
from studio_service.llm_json_schemas import (
    CUE_SHEET_SCHEMA,
    FORGE_PLAN_SCHEMA,
    PALETTE_SCHEMA,
    validate_against_schema,
)

import audio_studio_tools as tools  # noqa: E402


class ChatSchemaPayloadTests(unittest.TestCase):
    def _fake_urlopen(self, capture):
        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps(
                    {"choices": [{"message": {"content": '{"a": 1}'}}]}
                ).encode("utf-8")

        def fake(req, timeout=None):
            capture.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        return fake

    def test_json_schema_mode_sends_json_schema_response_format(self):
        captured = []
        with mock.patch.object(
            bundle.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            bundle._ollama_chat(
                FoundryConfig(),
                "sys",
                "user",
                json_mode=True,
                json_schema=PALETTE_SCHEMA,
                schema_name="forge_palette",
            )
        fmt = captured[0]["response_format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertEqual(fmt["json_schema"]["name"], "forge_palette")
        self.assertTrue(fmt["json_schema"]["strict"])
        self.assertEqual(fmt["json_schema"]["schema"], PALETTE_SCHEMA)
        self.assertFalse(fmt["json_schema"]["additionalProperties"])

    def test_json_mode_without_schema_keeps_legacy_json_object(self):
        captured = []
        with mock.patch.object(
            bundle.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            bundle._ollama_chat(FoundryConfig(), "sys", "user", json_mode=True)
        self.assertEqual(
            captured[0].get("response_format"), {"type": "json_object"}
        )

    def test_plain_mode_sends_no_response_format(self):
        captured = []
        with mock.patch.object(
            bundle.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            bundle._ollama_chat(FoundryConfig(), "sys", "user")
        self.assertNotIn("response_format", captured[0])


class GenerateSchemaPayloadTests(unittest.TestCase):
    def _fake_urlopen(self, capture):
        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps({"response": '{"cues": []}'}).encode("utf-8")

        def fake(req, timeout=None):
            capture.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        return fake

    def test_generate_with_schema_sends_schema_object_as_format(self):
        captured = []
        with mock.patch.object(
            tools.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            tools._ollama_generate("qwen3.5:4b", "prompt", json_schema=CUE_SHEET_SCHEMA)
        self.assertEqual(captured[0]["format"], CUE_SHEET_SCHEMA)
        self.assertIsInstance(captured[0]["format"], dict)

    def test_generate_without_schema_keeps_legacy_json_format(self):
        captured = []
        with mock.patch.object(
            tools.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            tools._ollama_generate("qwen3.5:4b", "prompt")
        self.assertEqual(captured[0]["format"], "json")


class CallSiteSchemaTests(unittest.TestCase):
    def _fake_chat_urlopen(self, capture, content):
        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps(
                    {"choices": [{"message": {"content": content}}]}
                ).encode("utf-8")

        def fake(req, timeout=None):
            capture.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        return fake

    def test_palette_call_site_sends_palette_schema(self):
        captured = []
        palette = json.dumps(
            {
                "primary": "#010203",
                "secondary": "#040506",
                "accent": "#070809",
                "highlight": "#0a0b0c",
                "mood": "dark",
                "tagline": "hi",
            }
        )
        with mock.patch.object(
            bundle.urllib.request,
            "urlopen",
            self._fake_chat_urlopen(captured, palette),
        ):
            out = bundle.expand_brief_via_local_llm("App", "tactical", "brief")
        self.assertEqual(out["primary"], "#010203")
        self.assertEqual(len(captured), 1)
        fmt = captured[0]["response_format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertEqual(fmt["json_schema"]["name"], "forge_palette")
        self.assertEqual(fmt["json_schema"]["schema"], PALETTE_SCHEMA)

    def test_plan_call_site_sends_plan_schema(self):
        captured = []
        plan = json.dumps(
            {"sprites": [{"name": "rogue", "prompt": "rogue", "frames": 8}]}
        )
        palette = json.dumps(
            {
                "primary": "#010203",
                "secondary": "#040506",
                "accent": "#070809",
                "highlight": "#0a0b0c",
                "mood": "dark",
                "tagline": "hi",
            }
        )
        # plan_assets calls the palette chat first, then the plan chat;
        # both go through the same urlopen, so the fake answers each
        # call in order.
        contents = [palette, plan]

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps(
                    {"choices": [{"message": {"content": contents.pop(0)}}]}
                ).encode("utf-8")

        def fake(req, timeout=None):
            captured.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        with mock.patch.object(bundle.urllib.request, "urlopen", fake):
            result = image_forge.plan_assets("a dark brief", cfg=FoundryConfig())
        self.assertEqual(result["sprites"][0]["name"], "rogue")
        self.assertEqual(len(captured), 2)
        palette_fmt = captured[0]["response_format"]
        plan_fmt = captured[1]["response_format"]
        self.assertEqual(palette_fmt["json_schema"]["name"], "forge_palette")
        self.assertEqual(palette_fmt["json_schema"]["schema"], PALETTE_SCHEMA)
        self.assertEqual(plan_fmt["json_schema"]["name"], "forge_plan")
        self.assertEqual(plan_fmt["json_schema"]["schema"], FORGE_PLAN_SCHEMA)
        self.assertNotEqual(
            palette_fmt["json_schema"]["schema"], plan_fmt["json_schema"]["schema"]
        )

    def test_cue_sheet_call_site_sends_cue_schema(self):
        captured = []

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps(
                    {
                        "response": json.dumps(
                            {
                                "cues": [
                                    {
                                        "id": "tap",
                                        "source": "ui_tap.wav",
                                        "role": "ui",
                                        "bus": "SFX",
                                        "target_peak_db": -3.0,
                                        "fade_ms": 2,
                                        "loop": False,
                                    }
                                ]
                            }
                        )
                    }
                ).encode("utf-8")

        def fake(req, timeout=None):
            captured.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sfx").mkdir()
            (root / "sfx" / "ui_tap.wav").write_bytes(b"RIFF")
            with (
                mock.patch.object(tools, "ROOT", root),
                mock.patch.object(tools.urllib.request, "urlopen", fake),
            ):
                result = tools.generate_cue_sheet(
                    {
                        "brief": "tap cue",
                        "source_dir": str(root / "sfx"),
                        "output_dir": "packed",
                        "use_llm": True,
                    }
                )
        self.assertTrue(result["llm_used"])
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["format"], CUE_SHEET_SCHEMA)


class WrongShapeStillCaughtTests(unittest.TestCase):
    """M28 unchanged: valid-JSON-wrong-shape still falls back, it
    just now should never arrive from a schema-enforcing sampler."""

    def test_plan_wrong_shape_falls_back_deterministic(self):
        with mock.patch.object(
            image_forge,
            "_ollama_chat",
            return_value=json.dumps({"sprites": "not a list"}),
        ):
            plan = image_forge.plan_assets("a dark brief", cfg=FoundryConfig())
        self.assertEqual(plan["source"], "deterministic_fallback")
        self.assertEqual(plan["sprites"][0]["name"], "player")

    def test_palette_bad_hex_keeps_default(self):
        with mock.patch.object(
            bundle,
            "_ollama_chat",
            return_value=json.dumps(
                {
                    "primary": "#GGGGGG",
                    "secondary": "#040506",
                    "accent": "#070809",
                    "highlight": "#0a0b0c",
                    "mood": "dark",
                    "tagline": "hi",
                }
            ),
        ):
            palette = bundle.expand_brief_via_local_llm("App", "tactical", "brief")
        self.assertEqual(palette["primary"], "#141824")

    def test_cue_wrong_shape_falls_back_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sfx").mkdir()
            (root / "sfx" / "boom.wav").write_bytes(b"RIFF")
            bad = json.dumps(
                {
                    "cues": [
                        {
                            "id": "boom",
                            "source": "boom.wav",
                            "role": "not_a_role",
                            "bus": "SFX",
                            "target_peak_db": -1.5,
                            "fade_ms": 2,
                            "loop": False,
                        }
                    ]
                }
            )
            with (
                mock.patch.object(tools, "ROOT", root),
                mock.patch.object(tools, "_ollama_generate", return_value=bad),
            ):
                result = tools.generate_cue_sheet(
                    {
                        "brief": "boom cue",
                        "source_dir": str(root / "sfx"),
                        "output_dir": "packed",
                        "use_llm": True,
                    }
                )
        # The invalid role is coerced to the default by _sanitize_cues
        # (M28 second gate), never silently trusted as given.
        self.assertEqual(result["cue_sheet"]["cues"][0]["role"], "sfx")
        self.assertNotEqual(
            result["cue_sheet"]["cues"][0].get("role"), "not_a_role"
        )


class SchemaValidatorTests(unittest.TestCase):
    def test_palette_schema_accepts_valid_rejects_bad(self):
        good = {
            "primary": "#112233",
            "secondary": "445566",
            "accent": "#778899",
            "highlight": "#aabbcc",
            "mood": "dark",
            "tagline": "hi",
        }
        self.assertEqual(validate_against_schema(good, PALETTE_SCHEMA), [])
        self.assertTrue(validate_against_schema({**good, "primary": "#GGGGGG"}, PALETTE_SCHEMA))
        self.assertTrue(validate_against_schema({k: v for k, v in good.items() if k != "mood"}, PALETTE_SCHEMA))
        self.assertTrue(validate_against_schema({**good, "extra": 1}, PALETTE_SCHEMA))
        self.assertTrue(validate_against_schema({**good, "tagline": "x" * 61}, PALETTE_SCHEMA))

    def test_plan_schema_accepts_valid_rejects_bad(self):
        good = {
            "sprites": [{"name": "hero", "prompt": "hero", "frames": 8}],
            "backgrounds": [{"name": "menu", "prompt": "menu", "width": 1080, "height": 1920}],
            "splash": [{"name": "splash", "prompt": "splash"}],
            "ui": [{"name": "button", "prompt": "button"}],
        }
        self.assertEqual(validate_against_schema(good, FORGE_PLAN_SCHEMA), [])
        self.assertTrue(validate_against_schema({**good, "sprites": [{"name": "hero", "prompt": "hero", "frames": 99}]}, FORGE_PLAN_SCHEMA))
        self.assertTrue(validate_against_schema({**good, "sprites": [{"name": "Hero!", "prompt": "hero"}]}, FORGE_PLAN_SCHEMA))
        self.assertTrue(validate_against_schema({k: v for k, v in good.items() if k != "ui"}, FORGE_PLAN_SCHEMA))
        self.assertTrue(validate_against_schema({**good, "sprites": [{"name": "hero", "prompt": "hero", "frames": True}]}, FORGE_PLAN_SCHEMA))

    def test_cue_schema_accepts_valid_rejects_bad(self):
        good = {
            "cues": [
                {
                    "id": "tap",
                    "source": "ui_tap.wav",
                    "role": "ui",
                    "bus": "SFX",
                    "target_peak_db": -3.0,
                    "fade_ms": 2,
                    "loop": False,
                }
            ]
        }
        self.assertEqual(validate_against_schema(good, CUE_SHEET_SCHEMA), [])
        self.assertTrue(validate_against_schema({"cues": [{**good["cues"][0], "bus": "WRONG"}]}, CUE_SHEET_SCHEMA))
        self.assertTrue(validate_against_schema({"cues": [{**good["cues"][0], "target_peak_db": -99.0}]}, CUE_SHEET_SCHEMA))
        self.assertTrue(validate_against_schema({"cues": [{**good["cues"][0], "fade_ms": 11}]}, CUE_SHEET_SCHEMA))
        self.assertTrue(validate_against_schema({"cues": "nope"}, CUE_SHEET_SCHEMA))


class GoldenFixtureSchemaConformanceTests(unittest.TestCase):
    """R23 amendment: the golden fixture's mock LLM outputs are the
    L1 schemas' expected-shape assertions — a mock that emits
    valid-JSON-wrong-shape fails the eval the same way a live model
    would fall back. The fixture is reused as-is, not rebuilt."""

    def test_golden_mock_outputs_conform_to_l1_schemas(self):
        fixture = ROOT / "tests" / "golden" / "forge_plan_cases.jsonl"
        cases = [json.loads(line) for line in fixture.read_text().splitlines() if line.strip()]
        checked = 0
        for case in cases:
            with self.subTest(case=case["id"]):
                if "mock_palette" in case:
                    self.assertEqual(
                        validate_against_schema(case["mock_palette"], PALETTE_SCHEMA), []
                    )
                    checked += 1
                if "mock_plan" in case:
                    self.assertEqual(
                        validate_against_schema(case["mock_plan"], FORGE_PLAN_SCHEMA), []
                    )
                    checked += 1
                if "mock_cues" in case:
                    self.assertEqual(
                        validate_against_schema({"cues": case["mock_cues"]}, CUE_SHEET_SCHEMA),
                        [],
                    )
                    checked += 1
        # 8 plan cases x (palette + plan) + 1 cue case.
        self.assertEqual(checked, 17)

    def test_golden_sensitivity_wrong_shape_mock_fails_validation(self):
        bad_palette = {
            "primary": "#GGGGGG",
            "secondary": "#040506",
            "accent": "#070809",
            "highlight": "#0a0b0c",
            "mood": "dark",
            "tagline": "hi",
        }
        self.assertTrue(validate_against_schema(bad_palette, PALETTE_SCHEMA))
        bad_plan = {
            "sprites": [{"name": "hero", "prompt": "hero", "frames": 99}],
            "backgrounds": [],
            "splash": [],
            "ui": [],
        }
        self.assertTrue(validate_against_schema(bad_plan, FORGE_PLAN_SCHEMA))


if __name__ == "__main__":
    unittest.main()
