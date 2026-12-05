"""Tests for P34 (M24, m34): the TCS table is honest.

- Unknown categories are rejected, not silently routed to the SFX batch
  (the old request_tcs_audio defaulted any category to
  forge_game_sfx_batch, and try_tcs_ipc_audio routed any unknown
  category to game.forge_sfx_batch as ambience).
- bgm.generate's result gates the loop export: a failed arrangement
  must not silently export whatever stale arrangement is in the DAW.
- _mcp_arguments raises on an unknown tool instead of sending a
  generic argument shape to a tool that does not expect it.
- The old _discover_mcp_tool "first tool the server happens to list"
  fallback is gone: no names[0] routing anywhere.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import tcs_audio_bridge as bridge


class TestUnknownCategoryRejected(unittest.TestCase):
    def test_request_rejects_unknown_category(self):
        for bad in ("karaoke", "sfx2", "", "BGM"):
            with self.assertRaises(ValueError, msg=bad):
                bridge.request_tcs_audio("x", bad, 1.0, Path("/tmp/out.wav"))

    def test_request_accepts_every_known_category(self):
        # Known categories are never rejected — they just find no TCS
        # running here and return None (NumPy fallback upstream).
        for category in bridge.MCP_TOOL_FOR_CATEGORY:
            with mock.patch.object(bridge, "try_tcs_ipc_audio", return_value=None), \
                    mock.patch.object(bridge, "try_tcs_mcp_audio", return_value=None), \
                    mock.patch.object(bridge, "try_tcs_rest_audio", return_value=None):
                self.assertIsNone(
                    bridge.request_tcs_audio("x", category, 1.0, Path("/tmp/out.wav")),
                    category,
                )

    def test_mcp_transport_returns_none_for_unknown_category(self):
        # No server is contacted: the unknown category is rejected
        # before any network call.
        self.assertIsNone(
            bridge.try_tcs_mcp_audio("x", "karaoke", 1.0, Path("/tmp/out.wav"))
        )

    def test_mcp_arguments_raises_on_unknown_tool(self):
        with self.assertRaises(ValueError):
            bridge._mcp_arguments(
                "generate_audio", "x", "sfx", 1.0, Path("/tmp/out.wav"), -16.0
            )

    def test_no_discovery_fallback_left(self):
        self.assertFalse(hasattr(bridge, "_discover_mcp_tool"))
        self.assertFalse(hasattr(bridge, "AUDIO_TOOL_CANDIDATES"))


class TestIpcRouting(unittest.TestCase):
    def test_unknown_category_makes_no_daw_call(self):
        calls = []
        with mock.patch.object(
            bridge, "_daw_rpc", side_effect=lambda m, p, timeout=40, cfg=None: calls.append(m) or {"ok": True}
        ):
            self.assertIsNone(
                bridge.try_tcs_ipc_audio("x", "stem", 1.0, Path("/tmp/out.wav"))
            )
        self.assertEqual(calls, [])

    def test_bgm_generate_failure_blocks_export(self):
        calls = []

        def fake_rpc(method, params, timeout=40, cfg=None):
            calls.append(method)
            if method == "bgm.generate":
                return None
            return {"files": ["staged.wav"]}

        with mock.patch.object(bridge, "_daw_rpc", side_effect=fake_rpc):
            self.assertIsNone(
                bridge.try_tcs_ipc_audio("x", "bgm", 8.0, Path("/tmp/out.wav"))
            )
        self.assertEqual(calls, ["bgm.generate"])

    def test_bgm_generate_success_exports_loop(self):
        calls = []
        staged = Path("/tmp/staged.wav")

        def fake_rpc(method, params, timeout=40, cfg=None):
            calls.append(method)
            if method == "bgm.generate":
                return {"arrangement": "ok"}
            return {"files": [str(staged)]}

        with mock.patch.object(bridge, "_daw_rpc", side_effect=fake_rpc), \
                mock.patch.object(bridge, "_copy_generated_wav", return_value=True):
            hit = bridge.try_tcs_ipc_audio("x", "bgm", 8.0, Path("/tmp/out.wav"))
        self.assertEqual(calls, ["bgm.generate", "audio.export_seamless_loop"])
        self.assertEqual(hit["engine"], "tcs_daw_ipc:audio.export_seamless_loop")


if __name__ == "__main__":
    unittest.main()
