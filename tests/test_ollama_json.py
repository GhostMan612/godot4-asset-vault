"""Tests for P27 (M28): Ollama structured output.

- ``_parse_llm_json_object`` parses plain, fenced, and prose-wrapped
  JSON and returns None (loud failure) for two objects, truncated
  output, and YAML-ish text — never silently merging garbage.
- ``_ollama_chat(json_mode=True)`` sends OpenAI-compatible
  ``response_format: {"type": "json_object"}``; json_mode=False
  sends no such field (the SVG caller must not request JSON).
- Callers record a parse failure in the artifact instead of
  mislabelling a deterministic plan/palette as LLM-made.
"""

import io
import json
import unittest
from unittest import mock

from studio_service import android_apk_bundle as bundle
from studio_service import image_forge
from studio_service.foundry_config import FoundryConfig


class ParseLlmJsonObjectTests(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(
            bundle._parse_llm_json_object('{"primary": "#112233"}'),
            {"primary": "#112233"},
        )

    def test_fenced_json(self):
        self.assertEqual(
            bundle._parse_llm_json_object('```json\n{"a": 1}\n```'),
            {"a": 1},
        )

    def test_prose_wrapped_json(self):
        self.assertEqual(
            bundle._parse_llm_json_object('Here is the plan: {"a": 1} hope that helps.'),
            {"a": 1},
        )

    def test_two_json_objects_fail_loud(self):
        # The old greedy regex merged these into one invalid blob.
        self.assertIsNone(bundle._parse_llm_json_object('{"a": 1} {"b": 2}'))

    def test_truncated_json_fails(self):
        self.assertIsNone(bundle._parse_llm_json_object('{"a": 1,'))

    def test_yaml_ish_fails(self):
        self.assertIsNone(bundle._parse_llm_json_object("sprites:\n  - hero\n  - mage\n"))

    def test_non_object_json_fails(self):
        self.assertIsNone(bundle._parse_llm_json_object('[1, 2, 3]'))
        self.assertIsNone(bundle._parse_llm_json_object(''))
        self.assertIsNone(bundle._parse_llm_json_object(None))


class OllamaChatJsonModeTests(unittest.TestCase):
    def _fake_urlopen(self, payload_capture):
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
            payload_capture.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        return fake

    def test_json_mode_sends_response_format(self):
        captured = []
        with mock.patch.object(
            bundle.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            out = bundle._ollama_chat(
                FoundryConfig(), "sys", "user", json_mode=True
            )
        self.assertEqual(out, '{"a": 1}')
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


class CallerFailureTests(unittest.TestCase):
    def test_palette_parse_failure_is_recorded(self):
        with mock.patch.object(
            bundle, "_ollama_chat", return_value="not json at all"
        ):
            palette = bundle.expand_brief_via_local_llm("App", "tactical", "brief")
        self.assertEqual(palette["primary"], "#141824")
        self.assertTrue(palette["source"].endswith(":json_parse_failed"))

    def test_palette_fenced_json_applies(self):
        with mock.patch.object(
            bundle,
            "_ollama_chat",
            return_value='```json\n{"primary": "#010203", "tagline": "hi"}\n```',
        ):
            palette = bundle.expand_brief_via_local_llm("App", "tactical", "brief")
        self.assertEqual(palette["primary"], "#010203")
        self.assertIn("ollama:", palette["source"])
        self.assertNotIn("json_parse_failed", palette["source"])

    def test_plan_parse_failure_stays_deterministic(self):
        with mock.patch.object(
            image_forge, "_ollama_chat", return_value="sprites: [hero]"
        ):
            plan = image_forge.plan_assets("a dark brief", cfg=FoundryConfig())
        self.assertEqual(plan["source"], "deterministic_fallback")
        self.assertEqual(plan.get("llm_error"), "json_parse_failed")

    def test_plan_valid_json_applies_and_labels_ollama(self):
        payload = json.dumps(
            {"sprites": [{"name": "rogue", "prompt": "rogue", "frames": 8}]}
        )
        with mock.patch.object(image_forge, "_ollama_chat", return_value=payload):
            plan = image_forge.plan_assets("a dark brief", cfg=FoundryConfig())
        self.assertEqual(plan["sprites"][0]["name"], "rogue")
        self.assertTrue(plan["source"].startswith("ollama:"))
        self.assertNotIn("llm_error", plan)


if __name__ == "__main__":
    unittest.main()
