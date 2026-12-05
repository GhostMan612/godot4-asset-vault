"""Tests for P30 (M33): IMAGE_BACKEND is honoured.

- choose_backend: an explicit request wins; otherwise the
  IMAGE_BACKEND env knob wins (including "procedural" with ComfyUI
  up); otherwise auto-detect order; "auto" is never returned.
- generate_image with IMAGE_BACKEND=procedural returns procedural
  even when ComfyUI is up.
- generate_background_asset honours "api" (mocked) and falls back
  to procedural when the API is unconfigured instead of crashing.
"""

import dataclasses
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio_service import android_apk_bundle as bundle
from studio_service import image_forge
from studio_service.foundry_config import FoundryConfig

PALETTE = {
    "primary": "#141824",
    "secondary": "#26324A",
    "accent": "#E6A23C",
    "highlight": "#4FD1C5",
}


def _cfg(**overrides):
    cfg = FoundryConfig()
    return dataclasses.replace(cfg, **overrides)


class ChooseBackendTests(unittest.TestCase):
    def test_explicit_request_wins_over_env(self):
        cfg = _cfg(image_backend="procedural")
        self.assertEqual(image_forge.choose_backend("comfyui", cfg), "comfyui")
        self.assertEqual(image_forge.choose_backend("api", cfg), "api")

    def test_env_procedural_wins_over_live_comfyui(self):
        cfg = _cfg(image_backend="procedural")
        with mock.patch.object(
            image_forge, "_backend_available", return_value=True
        ):
            self.assertEqual(image_forge.choose_backend("auto", cfg), "procedural")

    def test_env_explicit_backend_returned(self):
        cfg = _cfg(image_backend="diffusers")
        self.assertEqual(image_forge.choose_backend("auto", cfg), "diffusers")
        cfg = _cfg(image_backend="api")
        self.assertEqual(image_forge.choose_backend("", cfg), "api")

    def test_auto_detect_order_when_env_is_auto(self):
        cfg = _cfg(image_backend="auto")
        with mock.patch.object(
            image_forge, "_backend_available", side_effect=lambda n, c: n == "api"
        ):
            self.assertEqual(image_forge.choose_backend("auto", cfg), "api")

    def test_auto_detect_falls_through_to_procedural(self):
        cfg = _cfg(image_backend="auto")
        with mock.patch.object(
            image_forge, "_backend_available", return_value=False
        ):
            self.assertEqual(image_forge.choose_backend("auto", cfg), "procedural")

    def test_garbage_env_falls_through_to_detect(self):
        cfg = _cfg(image_backend="banana")
        with mock.patch.object(
            image_forge, "_backend_available", side_effect=lambda n, c: n == "comfyui"
        ):
            self.assertEqual(image_forge.choose_backend("auto", cfg), "comfyui")

    def test_never_returns_auto(self):
        cfg = _cfg(image_backend="auto")
        with mock.patch.object(
            image_forge, "_backend_available", return_value=True
        ):
            self.assertNotEqual(image_forge.choose_backend("auto", cfg), "auto")


class GenerateImageEnvTests(unittest.TestCase):
    def test_procedural_env_with_comfyui_up(self):
        cfg = _cfg(image_backend="procedural")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "img.png"
            with mock.patch.object(
                image_forge, "_backend_available", return_value=True
            ):
                res = image_forge.generate_image(
                    "a hero", out, width=64, height=64, cfg=cfg, palette=PALETTE
                )
            self.assertEqual(res["source"], "procedural")
            self.assertTrue(out.exists())


class ApkBackgroundApiTests(unittest.TestCase):
    def test_api_backend_uses_api_when_configured(self):
        cfg = _cfg(image_backend="api")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bg.png"
            from PIL import Image

            def fake_api(prompt, path, width, height, cfg):
                Image.new("RGB", (width, height), (1, 2, 3)).save(path)
                return {"backend": "api"}

            with mock.patch.object(
                image_forge, "_generate_via_api", fake_api
            ):
                res = bundle.generate_background_asset(
                    "App", "theme", 1080, 1920, out, palette=PALETTE, cfg=cfg
                )
            self.assertEqual(res["source"], "api")
            self.assertTrue(out.exists())

    def test_api_backend_falls_back_when_unconfigured(self):
        cfg = _cfg(image_backend="api")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bg.png"
            res = bundle.generate_background_asset(
                "App", "theme", 64, 64, out, palette=PALETTE, cfg=cfg
            )
            # No IMAGE_API_URL/KEY in this env: falls through to the
            # procedural renderer instead of raising.
            self.assertEqual(res["source"], "procedural_fallback")
            self.assertTrue(out.exists())

    def test_procedural_env_renders_procedural(self):
        cfg = _cfg(image_backend="procedural")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bg.png"
            res = bundle.generate_background_asset(
                "App", "theme", 64, 64, out, palette=PALETTE, cfg=cfg
            )
            self.assertEqual(res["source"], "procedural_fallback")
            self.assertTrue(out.exists())


if __name__ == "__main__":
    unittest.main()
