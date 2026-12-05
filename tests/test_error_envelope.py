"""Tests for P31 (M31, M23): one error envelope everywhere.

- Every forge success carries {"status": "ok"}; fallbacks carry
  "degraded": True + "fallback_reason" (backgrounds record the backend
  error instead of swallowing it; the NumPy synth records
  "tcs_unavailable").
- MCP isError fires on every failure: "error",
  "backend_unavailable", and a missing status — and NOT on a
  successful probe or a degraded-but-ok synth.
- REST: bad input (width="abc", duration_s="xx", malformed JSON,
  non-object body) returns 422, never 500; unknown routes 404 with
  the same envelope.
"""

import dataclasses
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from studio_service import android_apk_bundle as bundle
from studio_service.foundry_config import FoundryConfig
import audio_studio_mcp_server as mcp_server
from studio_service import vault_rest_api

PALETTE = {
    "primary": "#141824",
    "secondary": "#26324A",
    "accent": "#E6A23C",
    "highlight": "#4FD1C5",
}


def _cfg(**overrides):
    return dataclasses.replace(FoundryConfig(), **overrides)


class SynthEnvelopeTests(unittest.TestCase):
    def test_sfx_tcs_down_is_degraded_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sfx.wav"
            with mock.patch.object(
                bundle, "request_tcs_audio", return_value=None
            ):
                res = bundle.synthesize_ui_sfx("tap", out, cfg=_cfg())
            self.assertEqual(res["status"], "ok")
            self.assertTrue(res["degraded"])
            self.assertEqual(res["fallback_reason"], "tcs_unavailable")
            self.assertTrue(out.exists())

    def test_sfx_tcs_up_is_not_degraded(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sfx.wav"
            hit = {"engine": "tcs_mcp_http:game.forge_sfx_batch", "path": str(out)}
            with mock.patch.object(
                bundle, "request_tcs_audio", return_value=dict(hit)
            ):
                res = bundle.synthesize_ui_sfx("tap", out, cfg=_cfg())
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["degraded"])
        self.assertNotIn("fallback_reason", res)

    def test_bgm_tcs_down_is_degraded_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bgm.wav"
            with mock.patch.object(
                bundle, "request_tcs_audio", return_value=None
            ):
                res = bundle.synthesize_bgm_loop("title_theme", out, cfg=_cfg())
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["degraded"])
        self.assertEqual(res["fallback_reason"], "tcs_unavailable")


class BackgroundFallbackTests(unittest.TestCase):
    def test_api_failure_records_reason(self):
        cfg = _cfg(image_backend="api")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bg.png"
            res = bundle.generate_background_asset(
                "App", "theme", 64, 64, out, palette=PALETTE, cfg=cfg
            )
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["degraded"])
        self.assertIn("IMAGE_API_URL", res["fallback_reason"])
        self.assertEqual(res["source"], "procedural_fallback")

    def test_procedural_is_not_degraded(self):
        cfg = _cfg(image_backend="procedural")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bg.png"
            res = bundle.generate_background_asset(
                "App", "theme", 64, 64, out, palette=PALETTE, cfg=cfg
            )
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["degraded"])
        self.assertNotIn("fallback_reason", res)


class McpIsErrorTests(unittest.TestCase):
    def _call(self, name, arguments=None):
        return mcp_server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }
        )

    def test_degraded_synth_is_not_an_error(self):
        # _foundry_module loads a FRESH copy of the bundle module, so
        # patch it to return the normally-imported module (whose
        # request_tcs_audio we stub); the output path must be inside
        # ROOT or _foundry_output rejects it (M45 sandbox).
        import audio_studio_tools as tools

        out_dir = ROOT / "generated_bundles" / "test-envelope"
        out = out_dir / "s.wav"
        try:
            with mock.patch.object(
                bundle, "request_tcs_audio", return_value=None
            ):
                with mock.patch.object(
                    tools, "_foundry_module", return_value=bundle
                ):
                    res = self._call(
                        "synthesize_ui_sfx",
                        {"kind": "tap", "output_path": str(out)},
                    )
            self.assertFalse(res["result"]["isError"])
            payload = json.loads(res["result"]["content"][0]["text"])
            self.assertEqual(payload["status"], "ok")
            self.assertTrue(payload["degraded"])
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)

    def test_sheet_image_procedural_without_backend(self):
        # M43: with nothing configured the tool succeeds procedurally
        # instead of refusing with backend_unavailable. Auto-detect is
        # forced off so the test is deterministic even on a machine
        # with ComfyUI/Diffusers installed.
        import audio_studio_tools as tools
        from studio_service import image_forge

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(tools, "ROOT", Path(tmp)), mock.patch.dict(
                os.environ, {"IMAGE_BACKEND": ""}
            ), mock.patch.object(image_forge, "_backend_available", return_value=False):
                res = self._call(
                    "generate_sheet_image",
                    {"prompt": "tactical emblem", "output_path": "sheet.png"},
                )
            payload = json.loads(res["result"]["content"][0]["text"])
            self.assertFalse(res["result"]["isError"])
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["source"], "procedural")
            self.assertTrue((Path(tmp) / "sheet.png").is_file())

    def test_tts_backend_unavailable_is_an_error(self):
        # backend_unavailable is still an MCP error — now exercised via
        # tts_synthesize, since generate_sheet_image no longer refuses.
        # patch.dict restores os.environ afterwards, so the pop of
        # TTS_COMMAND below does not leak into other tests.
        with mock.patch.dict(os.environ, {}), mock.patch.object(
            shutil, "which", return_value=None
        ):
            os.environ.pop("TTS_COMMAND", None)
            res = self._call("tts_synthesize", {"text": "hi", "out_path": "x.wav"})
        self.assertTrue(res["result"]["isError"])
        payload = json.loads(res["result"]["content"][0]["text"])
        self.assertEqual(payload["status"], "backend_unavailable")

    def test_probe_is_not_an_error(self):
        res = self._call("tcs_probe", {})
        self.assertFalse(res["result"]["isError"])
        payload = json.loads(res["result"]["content"][0]["text"])
        self.assertEqual(payload["status"], "ok")

    def test_unknown_tool_is_an_error(self):
        res = self._call("no_such_tool", {})
        self.assertTrue(res["result"]["isError"])


class RestEnvelopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="vault_rest_env_")
        cls._bundles = Path(cls._tmp.name) / "bundles"
        cls._bundles.mkdir()
        cls._patcher = mock.patch.object(
            vault_rest_api, "BUNDLES_DIR", cls._bundles
        )
        cls._patcher.start()
        cls._server = ThreadingHTTPServer(
            ("127.0.0.1", 0), vault_rest_api.VaultAPIHandler
        )
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(
            target=cls._server.serve_forever, daemon=True
        )
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        cls._patcher.stop()
        cls._tmp.cleanup()

    def _post(self, path, body, raw=False):
        data = body if raw else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _get(self, path):
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=30
            ) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_background_bad_width_is_422(self):
        code, payload = self._post(
            "/api/v1/assets/background", {"width": "abc"}
        )
        self.assertEqual(code, 422)
        self.assertEqual(payload["status"], "error")

    def test_background_good_width_is_200_ok(self):
        code, payload = self._post(
            "/api/v1/assets/background", {"width": 64, "height": 64}
        )
        self.assertEqual(code, 200)
        self.assertEqual(payload["status"], "ok")

    def test_bgm_bad_duration_is_422(self):
        code, payload = self._post(
            "/api/v1/assets/bgm", {"duration_s": "xx"}
        )
        self.assertEqual(code, 422)
        self.assertEqual(payload["status"], "error")

    def test_malformed_json_is_422(self):
        code, payload = self._post("/api/v1/assets/bgm", b"{not json", raw=True)
        self.assertEqual(code, 422)
        self.assertEqual(payload["status"], "error")

    def test_non_object_body_is_422(self):
        code, payload = self._post("/api/v1/assets/bgm", [1, 2, 3])
        self.assertEqual(code, 422)
        self.assertEqual(payload["status"], "error")

    def test_unknown_route_is_404_with_envelope(self):
        code, payload = self._get("/api/v1/nope")
        self.assertEqual(code, 404)
        self.assertEqual(payload["status"], "error")


if __name__ == "__main__":
    unittest.main()
