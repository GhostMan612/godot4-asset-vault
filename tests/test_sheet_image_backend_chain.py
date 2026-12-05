"""Tests for P36 (M43): generate_sheet_image routes through the same
backend chain as the forge.

The old tool refused with backend_unavailable unless IMAGE_BACKEND was
comfyui/diffusers — api and procedural were unreachable, and with
nothing configured an MCP client got a refusal where the forge would
have succeeded procedurally. Now the tool calls
studio_service.image_forge.generate_image: explicit backend > env >
auto-detect, and any backend failure degrades to procedural with the
reason recorded in `source`.
"""

import os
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

import audio_studio_tools as tools  # noqa: E402
from studio_service import image_forge  # noqa: E402


def _png_size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as im:
        return im.size


class TestSheetImageBackendChain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._root_patch = mock.patch.object(tools, "ROOT", self.root)
        self._root_patch.start()
        # No backend configured anywhere: IMAGE_BACKEND empty, no API
        # key, no ComfyUI. Auto-detect is forced off so the "auto"
        # test is deterministic even on a machine with backends up.
        self._env_patch = mock.patch.dict(
            os.environ,
            {"IMAGE_BACKEND": "", "IMAGE_API_URL": "", "IMAGE_API_KEY": "", "OPENAI_API_KEY": ""},
        )
        self._env_patch.start()
        self._avail_patch = mock.patch.object(
            image_forge, "_backend_available", return_value=False
        )
        self._avail_patch.start()

    def tearDown(self):
        self._avail_patch.stop()
        self._env_patch.stop()
        self._root_patch.stop()
        self.tmp.cleanup()

    def _call(self, **arguments):
        arguments.setdefault("prompt", "tactical emblem")
        arguments.setdefault("output_path", "sheet.png")
        return tools.generate_sheet_image(arguments)

    def test_procedural_explicit(self):
        res = self._call(backend="procedural")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["source"], "procedural")
        out = self.root / "sheet.png"
        self.assertTrue(out.is_file())
        self.assertEqual(_png_size(out), (1344, 768))

    def test_nothing_configured_degrades_to_procedural(self):
        res = self._call()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["source"], "procedural")
        self.assertTrue((self.root / "sheet.png").is_file())

    def test_api_unconfigured_degrades_not_refuses(self):
        res = self._call(backend="api")
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["source"].startswith("procedural_fallback(api:"))
        self.assertIn("IMAGE_API_URL", res["source"])
        self.assertTrue((self.root / "sheet.png").is_file())

    def test_comfyui_down_degrades_not_refuses(self):
        res = self._call(backend="comfyui")
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["source"].startswith("procedural_fallback(comfyui:"))
        self.assertTrue((self.root / "sheet.png").is_file())

    def test_env_backend_honoured_when_no_arg(self):
        with mock.patch.dict(os.environ, {"IMAGE_BACKEND": "procedural"}):
            res = self._call()
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["source"], "procedural")

    def test_explicit_backend_beats_env(self):
        # choose_backend precedence: explicit request > env knob.
        with mock.patch.dict(os.environ, {"IMAGE_BACKEND": "comfyui"}):
            res = self._call(backend="procedural")
        self.assertEqual(res["source"], "procedural")

    def test_schema_advertises_all_backends(self):
        backend_enum = tools.TOOLS["generate_sheet_image"]["input_schema"]["properties"]["backend"]["enum"]
        self.assertEqual(
            backend_enum, ["auto", "comfyui", "api", "diffusers", "procedural"]
        )


if __name__ == "__main__":
    unittest.main()
