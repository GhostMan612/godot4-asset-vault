"""Nits sweep (P45): m2, m4, m6, m11-m14, m16, m18, m19, m22, m24, m26, m28.

Each listed nit is fixed or documented:

- m2 (fixed): modular_operative.tscn no longer ext_resources the
  palette_swap shader — nothing in the scene referenced it; the script
  loads it at runtime. Layers stay texture-less by design (the caller
  populates them), which the test records, not fixes.
- m4 (stale): the cited dead clause (``JavaScriptBridge``) and unused
  variable (``_unused``) do not exist in vault_dock_plugin.gd — not at
  current main, and not at the audit baseline either (``git grep`` over
  86e3c6e finds no ``JavaScriptBridge`` anywhere). No code change.
- m6 (fixed): the main scene vault_gallery.tscn now instances the
  expansion showcase; the three sub-gallery scenes stay bare
  placeholders (the showcase builds its tabs in code).
- m11 (fixed): the MCP server docstring no longer names a
  Windows-only path.
- m12 (fixed): forge_status reports AUDIO_SOURCES, the one constant
  in tcs_audio_bridge, in the documented transport order.
- m13 (fixed): forge_backgrounds adds the per-background index once
  (default seeds 1000..1003, explicit seed S -> S..S+3).
- m14 (stale): no ``if not row`` / ``image_backdrop`` exists anywhere
  in the repo; the current _normalize_grid skips fully-transparent
  tiles per cell by design. No code change.
- m16 (fixed): pack_cues output caps are raised and truncation is
  marked instead of silent.
- m18 (fixed): planned_asset_count counts deliverables (plan items +
  audio tracks + manifest + ZIP + Play Store package), documented as
  not a file count.
- m19 (fixed): tagline clamped to the Play 80-char max on both paths.
- m22 (fixed): pack_cues has a 120 s timeout; the MCP stdio loop
  caps request lines at 1 MiB; the MCP HTTP handler caps bodies at
  1 MiB (413). tts_synthesize already had its timeout and
  generate_sheet_image has no subprocess call — those legs were
  already fixed/stale.
- m24 (docs): --http is documented as single-shot JSON-RPC POST, not
  MCP streamable HTTP.
- m26 (fixed): LLM-supplied SVGs are sanitized before being written.
- m28 (stale): docs/AUDIO_STUDIO.md contains no "60-second timeout"
  claim at all (no "60", no "second"); the planning timeout is 180 s.
  No code change.
"""

import importlib.util
import io
import json
import subprocess
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from studio_service import android_apk_bundle as bundle
from studio_service import forge_pipeline as pipeline
from studio_service import image_forge as forge
from studio_service import tcs_audio_bridge as bridge


def _load_server():
    spec = importlib.util.spec_from_file_location(
        "audio_studio_mcp_server", ROOT / "tools" / "audio_studio_mcp_server.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_tools():
    spec = importlib.util.spec_from_file_location(
        "audio_studio_tools", ROOT / "tools" / "audio_studio_tools.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestSceneNits(unittest.TestCase):
    def test_modular_operative_has_no_dead_shader_ref(self):
        # m2: the palette_swap ext_resource is gone (the script loads
        # the shader at runtime); the script ext_resource stays, and
        # load_steps drops 3 -> 2. Layers stay texture-less by design.
        text = (ROOT / "tacplanshooter_hd" / "scenes" / "modular_operative.tscn").read_text()
        self.assertNotIn("palette_swap.gdshader", text)
        self.assertIn('path="../scripts/modular_operative.gd"', text)
        self.assertIn("load_steps=2", text)
        for layer in ("BodyLayer", "VestLayer", "HelmetLayer", "WeaponLayer", "SquadRingLayer"):
            self.assertIn(f'[node name="{layer}" type="Sprite2D" parent="."]', text)

    def test_main_scene_instances_the_showcase(self):
        # m6: vault_gallery.tscn (project.godot's main scene) instances
        # vault_expansion_showcase.tscn; load_steps = 1 ext + 1.
        text = (ROOT / "showcase" / "vault_gallery.tscn").read_text()
        self.assertIn('path="res://showcase/vault_expansion_showcase.tscn"', text)
        self.assertIn('instance=ExtResource("1_showcase")', text)
        self.assertIn("load_steps=2", text)
        self.assertTrue((ROOT / "showcase" / "vault_expansion_showcase.tscn").exists())


class TestDocstringAndDocsNits(unittest.TestCase):
    def test_mcp_docstring_has_no_windows_path(self):
        # m11: no C:/ or C:\ path anywhere in the server docstring.
        server = _load_server()
        doc = server.__doc__ or ""
        self.assertNotIn("C:/", doc)
        self.assertNotIn("C:\\", doc)
        self.assertIn("generated_bundles", doc)

    def test_http_documented_as_single_shot_not_streamable(self):
        # m24: FORGE_MCP.md + the --http help say single-shot POST,
        # not MCP streamable HTTP.
        text = (ROOT / "docs" / "FORGE_MCP.md").read_text()
        block = text[text.index("Optional HTTP JSON-RPC endpoint"):]
        block = block[: block.index("The REST forge API")]
        self.assertIn("single-shot", block)
        self.assertIn("streamable", block)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "audio_studio_mcp_server.py"), "--http", "--help"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("streamable", proc.stdout)


class TestAudioSourcesNit(unittest.TestCase):
    def test_forge_status_reports_the_canonical_list(self):
        # m12: one constant, in the documented transport order.
        self.assertEqual(
            list(bridge.AUDIO_SOURCES),
            ["tcs_daw_ipc", "tcs_mcp_http", "tcs_mcp_stdio", "tcs_rest", "numpy_lufs_synth"],
        )
        status = pipeline.forge_status()
        self.assertEqual(status["audio_sources"], list(bridge.AUDIO_SOURCES))


class TestSeedNit(unittest.TestCase):
    def _seeds(self, seed):
        seen = []

        def fake_generate_image(*, seed, **_kwargs):
            seen.append(seed)
            return {"status": "ok", "seed": seed}

        with mock.patch.object(forge, "generate_image", fake_generate_image):
            import tempfile

            # The forge sandbox requires outputs inside the vault root.
            with tempfile.TemporaryDirectory(prefix="nits_", dir=str(ROOT)) as tmp:
                forge.forge_backgrounds("brief", output_root=tmp, seed=seed)
        return seen

    def test_default_seeds_add_index_once(self):
        # m13: defaults were 1000, 1002, 1004, 1006 (idx added twice).
        self.assertEqual(self._seeds(None), [1000, 1001, 1002, 1003])

    def test_explicit_seed_adds_index_once(self):
        self.assertEqual(self._seeds(500), [500, 501, 502, 503])


class TestPackCuesNits(unittest.TestCase):
    def test_truncation_is_marked_not_silent(self):
        # m16: short output passes whole; long output keeps the tail
        # and says so.
        tools = _load_tools()
        self.assertEqual(tools._tail_with_marker("abc", 10), "abc")
        long_text = "x" * 100 + "TAIL"
        marked = tools._tail_with_marker(long_text, 10)
        self.assertIn("truncated", marked)
        self.assertTrue(marked.endswith("TAIL"))

    def test_pack_cues_malformed_sheet_is_an_error_envelope(self):
        # W3 removed the 120 s subprocess timeout (m22) along with the
        # subprocess itself: pack_cues now calls the packer in-process
        # (pack_audio_assets.main), and an in-process call has no
        # timeout to enforce. What survives is the error-envelope
        # contract: a packer failure surfaces as status "error" with
        # the traceback on stderr. An empty sheet is malformed — the
        # packer requires the "pack" key — so it exercises that path.
        tools = _load_tools()
        import tempfile

        # pack_cues sandboxes the cue-sheet path: it must be under ROOT.
        with tempfile.TemporaryDirectory(prefix="nits_", dir=str(ROOT)) as tmp:
            sheet = Path(tmp) / "cues.json"
            sheet.write_text("{}", encoding="utf-8")
            out = tools.pack_cues({"cue_sheet": str(sheet)})
        self.assertEqual(out["status"], "error")
        self.assertEqual(out["returncode"], 1)
        self.assertIn("KeyError", out["stderr"])
        self.assertIn("'pack'", out["stderr"])

    def test_pack_cues_returns_whole_short_stdout(self):
        # m16: the in-process pack (W3) returns the packer's whole
        # short stdout, untruncated and unmarked. A dry run over a
        # valid empty sheet prints one short line and writes nothing,
        # so the envelope stdout is exactly that line.
        tools = _load_tools()
        import tempfile

        # pack_cues sandboxes the cue-sheet path: it must be under ROOT.
        # The sheet must carry the keys the packer requires ("pack",
        # "source_dir", "output_dir"); an empty {} sheet is malformed
        # and raises KeyError: 'pack' (see the test above).
        sheet_text = json.dumps(
            {
                "pack": "nits",
                "source_dir": "audio",
                "output_dir": "nits_tmp/out",
                "buses": [],
                "cues": [],
            }
        )
        with tempfile.TemporaryDirectory(prefix="nits_", dir=str(ROOT)) as tmp:
            sheet = Path(tmp) / "cues.json"
            sheet.write_text(sheet_text, encoding="utf-8")
            out = tools.pack_cues({"cue_sheet": str(sheet), "dry_run": True})
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["returncode"], 0)
        self.assertEqual(out["stdout"], "DRY RUN: 0 cues, 0 buses\n")
        self.assertNotIn("truncated", out["stdout"])


class TestPlannedCountNit(unittest.TestCase):
    def test_planned_count_counts_deliverables(self):
        # m18: 3 sprites + 2 backgrounds + 2 splash + 3 UI + 6 SFX +
        # 3 BGM + manifest + ZIP + Play Store package = 22. Ollama is
        # forced off so the deterministic fallback plan is used.
        with (
            mock.patch.object(forge, "_ollama_chat", return_value=None),
            mock.patch.object(bundle, "_ollama_chat", return_value=None),
        ):
            plan = pipeline.forge_plan("brief", "App", "tactical")
        self.assertEqual(plan["planned_asset_count"], 22)


class TestTaglineNit(unittest.TestCase):
    def test_default_tagline_uses_80_chars(self):
        # m19: the old default cut the brief at 72; Play allows 80.
        brief = "x" * 100
        with mock.patch.object(bundle, "_ollama_chat", return_value=None):
            palette = bundle.expand_brief_via_local_llm("App", "tactical", brief)
        self.assertEqual(palette["tagline"], "x" * 80)

    def test_llm_tagline_is_clamped_to_80(self):
        long_tag = "y" * 100
        payload = json.dumps(
            {
                "primary": "#141824", "secondary": "#26324A", "accent": "#E6A23C",
                "highlight": "#4FD1C5", "mood": "dark", "tagline": long_tag,
            }
        )
        with mock.patch.object(bundle, "_ollama_chat", return_value=payload):
            palette = bundle.expand_brief_via_local_llm("App", "tactical", "brief")
        self.assertEqual(palette["tagline"], "y" * 80)


class TestSvgSanitizerNit(unittest.TestCase):
    SAFE = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
        '<rect x="10" y="10" width="100" height="100" fill="#E6A23C"/></svg>'
    )

    def test_safe_emblem_survives(self):
        out = bundle._sanitize_svg(self.SAFE)
        self.assertIsNotNone(out)
        self.assertIn("<rect", out)
        self.assertIn("#E6A23C", out)

    def test_script_and_handlers_are_stripped(self):
        dirty = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            '<script>alert(1)</script>'
            '<foreignObject><div>hi</div></foreignObject>'
            '<rect x="1" y="1" width="10" height="10" onload="evil()" onclick="evil()"/>'
            "</svg>"
        )
        out = bundle._sanitize_svg(dirty)
        self.assertIsNotNone(out)
        self.assertNotIn("script", out.lower())
        self.assertNotIn("foreignObject", out)
        self.assertNotIn("onload", out)
        self.assertNotIn("onclick", out)
        self.assertIn("<rect", out)

    def test_external_href_dropped_fragment_kept(self):
        dirty = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            '<defs><linearGradient id="g"><stop offset="0" stop-color="#fff"/></linearGradient></defs>'
            '<rect fill="url(#g)" width="10" height="10"/>'
            '<image href="https://example.com/evil.png" width="10" height="10"/>'
            "</svg>"
        )
        out = bundle._sanitize_svg(dirty)
        self.assertIsNotNone(out)
        self.assertNotIn("example.com", out)
        self.assertIn("url(#g)", out)

    def test_malformed_and_non_svg_return_none(self):
        self.assertIsNone(bundle._sanitize_svg("<svg><rect"))
        self.assertIsNone(bundle._sanitize_svg("<html><body>hi</body></html>"))

    def test_emblem_writes_sanitized_file_only(self):
        import tempfile

        dirty = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            '<script>alert(1)</script><rect width="10" height="10" fill="#fff"/></svg>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "emblem.svg"
            with mock.patch.object(bundle, "_ollama_chat", return_value=dirty):
                img, source = bundle.generate_svg_emblem_via_ollama(
                    "App", "tactical", {"accent": "#E6A23C", "highlight": "#4FD1C5"}, 64, out_path
                )
            self.assertTrue(out_path.exists())
            self.assertNotIn("script", out_path.read_text().lower())
            self.assertNotEqual(source, "procedural")
        # Unparseable LLM output writes nothing and falls back.
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "emblem.svg"
            with mock.patch.object(bundle, "_ollama_chat", return_value="not svg at all"):
                img, source = bundle.generate_svg_emblem_via_ollama(
                    "App", "tactical", {"accent": "#E6A23C", "highlight": "#4FD1C5"}, 64, out_path
                )
            self.assertEqual((img, source), (None, "procedural"))
            self.assertFalse(out_path.exists())


class TestStdioLineCapNit(unittest.TestCase):
    def test_overlong_line_gets_parse_error_and_server_continues(self):
        # m22: a >1 MiB line is answered -32700 and drained; the next
        # valid request still gets a response.
        server = _load_server()
        huge = "x" * (server.MAX_STDIO_LINE_BYTES + 10) + "\n"
        good = json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}) + "\n"
        in_stream = io.StringIO(huge + good)
        out_stream = io.StringIO()
        server._serve_stdio(in_stream, out_stream)
        responses = [json.loads(line) for line in out_stream.getvalue().splitlines()]
        self.assertEqual(len(responses), 2)
        self.assertEqual(responses[0]["error"]["code"], -32700)
        self.assertIn("exceeds", responses[0]["error"]["message"])
        self.assertEqual(responses[1]["id"], 7)
        self.assertIn("result", responses[1])

    def test_non_object_lines_get_invalid_request_and_server_continues(self):
        # R3 (M1): the repro lines that used to kill the server —
        # a JSON array, string, and number — are answered -32600 and
        # the following ping is still answered.
        server = _load_server()
        lines = "[]\n\"x\"\n42\n" + json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}) + "\n"
        in_stream = io.StringIO(lines)
        out_stream = io.StringIO()
        server._serve_stdio(in_stream, out_stream)
        responses = [json.loads(line) for line in out_stream.getvalue().splitlines()]
        self.assertEqual(len(responses), 4)
        for response in responses[:3]:
            self.assertEqual(response["error"]["code"], -32600)
            self.assertIsNone(response["id"])
        self.assertEqual(responses[3]["id"], 9)
        self.assertIn("result", responses[3])

    def test_truthy_non_dict_params_get_invalid_request(self):
        # R3 (M1): params:[1] used to crash on params.get("name").
        server = _load_server()
        bad = json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": [1]}) + "\n"
        good = json.dumps({"jsonrpc": "2.0", "id": 12, "method": "ping"}) + "\n"
        in_stream = io.StringIO(bad + good)
        out_stream = io.StringIO()
        server._serve_stdio(in_stream, out_stream)
        responses = [json.loads(line) for line in out_stream.getvalue().splitlines()]
        self.assertEqual(len(responses), 2)
        self.assertEqual(responses[0]["error"]["code"], -32600)
        self.assertEqual(responses[0]["id"], 11)
        self.assertEqual(responses[1]["id"], 12)
        self.assertIn("result", responses[1])

    def test_id_less_method_call_is_notification_then_ping_answered(self):
        # R3 (m6): a method call without "id" is a notification —
        # no reply at all, not even with id: null — and the server
        # keeps serving the next request.
        server = _load_server()
        lines = (
            json.dumps({"jsonrpc": "2.0", "method": "tools/list"}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 13, "method": "ping"}) + "\n"
        )
        in_stream = io.StringIO(lines)
        out_stream = io.StringIO()
        server._serve_stdio(in_stream, out_stream)
        responses = [json.loads(line) for line in out_stream.getvalue().splitlines()]
        self.assertEqual(len(responses), 1)
        self.assertEqual(responses[0]["id"], 13)
        self.assertIn("result", responses[0])

    def test_http_body_over_1mib_is_413(self):
        # m22: the MCP HTTP handler caps bodies at 1 MiB like the REST API.
        server = _load_server()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ForgeHTTPHandler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            conn = HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
            body = b"x" * (server.MAX_HTTP_BODY_BYTES + 1)
            conn.request("POST", "/mcp", body=body, headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 413)
            conn.close()
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
