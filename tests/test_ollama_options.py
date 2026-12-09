"""Tests for P28 (M29, M30): Ollama runtime options + Modelfile.

- FoundryConfig defaults: model qwen3.5:4b, num_ctx 4096, seed 42.
- _ollama_chat and _ollama_generate send an ``options`` block with
  seed/num_ctx/num_predict/temperature/top_p.
- A 10 KB brief is truncated to the 8000-char prompt budget and the
  plan call still succeeds.
- The checked-in Modelfile pins qwen3.5:4b with matching parameters.
"""

import json
import unittest
from pathlib import Path
from unittest import mock

from studio_service import android_apk_bundle as bundle
from studio_service import image_forge
from studio_service.foundry_config import FoundryConfig

ROOT = Path(__file__).resolve().parent.parent


class ConfigDefaultsTests(unittest.TestCase):
    def test_model_and_options_defaults(self):
        cfg = FoundryConfig()
        self.assertEqual(cfg.ollama_model, "qwen3.5:4b")
        self.assertEqual(cfg.ollama_num_ctx, 4096)
        self.assertEqual(cfg.ollama_num_predict, 512)
        self.assertEqual(cfg.ollama_seed, 42)
        self.assertEqual(cfg.ollama_temperature, 0.25)
        self.assertEqual(cfg.ollama_top_p, 0.9)
        self.assertEqual(cfg.ollama_max_brief_chars, 8000)


class OllamaOptionsTests(unittest.TestCase):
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

    def test_chat_sends_options(self):
        captured = []
        with mock.patch.object(
            bundle.urllib.request, "urlopen", self._fake_urlopen(captured)
        ):
            bundle._ollama_chat(FoundryConfig(), "sys", "user")
        options = captured[0]["options"]
        self.assertEqual(options["seed"], 42)
        self.assertEqual(options["num_ctx"], 4096)
        self.assertEqual(options["num_predict"], 512)
        self.assertEqual(options["temperature"], 0.25)
        self.assertEqual(options["top_p"], 0.9)
        # REA pass 2 §2.5: keep_alive is a TOP-LEVEL field — inside
        # `options` Ollama warns-and-skips it (silent no-op).
        self.assertEqual(captured[0]["keep_alive"], "5m")
        self.assertNotIn("keep_alive", options)

    def test_generate_sends_options(self):
        import tools.audio_studio_tools as tools

        captured = []

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps({"response": '{"cues": []}'}).encode("utf-8")

        def fake(req, timeout=None):
            captured.append(json.loads(req.data.decode("utf-8")))
            return FakeResp()

        with mock.patch.object(tools.urllib.request, "urlopen", fake):
            out = tools._ollama_generate("qwen3.5:4b", "prompt")
        self.assertEqual(out, '{"cues": []}')
        options = captured[0]["options"]
        self.assertEqual(options["seed"], 42)
        self.assertEqual(options["num_ctx"], 4096)
        self.assertEqual(captured[0]["format"], "json")
        # REA pass 2 §2.5: keep_alive is a TOP-LEVEL /api/generate
        # field, not an `options` member (same silent-no-op bug as chat).
        self.assertEqual(captured[0]["keep_alive"], "5m")
        self.assertNotIn("keep_alive", options)


class BriefBudgetTests(unittest.TestCase):
    def test_truncate_brief(self):
        cfg = FoundryConfig()
        self.assertEqual(bundle._truncate_brief("x" * 100, cfg), "x" * 100)
        self.assertEqual(len(bundle._truncate_brief("y" * 20000, cfg)), 8000)

    def test_10kb_brief_truncated_and_plan_succeeds(self):
        seen = []

        def fake_chat(cfg, system, user, timeout=60, json_mode=False, **_kwargs):
            seen.append(user)
            return None  # no LLM: deterministic plan must still come back

        brief = "z" * 10_240
        with mock.patch.object(image_forge, "_ollama_chat", fake_chat):
            with mock.patch.object(bundle, "_ollama_chat", fake_chat):
                plan = image_forge.plan_assets(brief, cfg=FoundryConfig())
        self.assertEqual(plan["source"], "deterministic_fallback")
        self.assertTrue(plan["sprites"])
        self.assertTrue(seen)
        for user_prompt in seen:
            self.assertLess(len(user_prompt), len(brief) + 200)
            # The brief portion itself is within budget.
            self.assertIn("Brief: ", user_prompt)
            brief_part = user_prompt.split("Brief: ", 1)[1]
            self.assertLessEqual(len(brief_part), 8000)


class ModelfileTests(unittest.TestCase):
    def test_modelfile_pins_model_and_params(self):
        text = (ROOT / "Modelfile").read_text(encoding="utf-8")
        self.assertIn("FROM qwen3.5:4b", text)
        self.assertIn("PARAMETER num_ctx 4096", text)
        self.assertIn("PARAMETER num_predict 512", text)
        self.assertIn("PARAMETER seed 42", text)
        self.assertIn("PARAMETER temperature 0.25", text)


if __name__ == "__main__":
    unittest.main()
