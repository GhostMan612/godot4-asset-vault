"""Tests for T2: DAW-bound params gated at the bridge boundary.

Pack 9 §9.1 puts a schema gate in front of every AI→DAW dispatch.
The bridge gated inconsistently: the SFX branch clamped duration,
but ``generate_ai_audio_stem`` passed it raw, the ``export_*``
branches passed ``target_lufs`` raw, and ``tcs_generate_pack``
took a caller-supplied ``bpm`` with no validation before dispatch.

- ``duration_sec`` clamps to 0.05–10.0 s (the SFX branch's shape),
  so a stem request with ``duration_s=1e9`` is clamped, not forwarded.
- ``target_lufs`` outside -70..0 LUFS raises ValueError.
- ``bpm`` outside 40–240 raises ValueError in ``tcs_generate_pack``
  before any socket activity.
- In-range values pass through unchanged, so the existing
  happy-path callers (``forge_audio_pack``, ``synthesize_ui_sfx``,
  ``synthesize_bgm_loop``) are unaffected.

Tests call the bridge directly, bypassing the upstream-bounded
callers — that is the point: the gate lives at the boundary.
"""

import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import tcs_audio_bridge as bridge


def _args(tool, duration_s=1.0, target_lufs=-16.0, **kw):
    return bridge._mcp_arguments(
        tool, "cinematic ambient loop", "stem", duration_s,
        Path("/tmp/out.wav"), target_lufs, **kw,
    )


class TestStemDurationClamped(unittest.TestCase):
    def test_huge_duration_clamped_not_forwarded(self):
        # The M36 case: duration_s=1e9 would allocate a ~350 GB
        # linspace downstream. The bridge clamps it to 10.0 s.
        args = _args("generate_ai_audio_stem", duration_s=1e9)
        self.assertEqual(args["duration_sec"], 10.0)

    def test_tiny_duration_clamped_to_floor(self):
        args = _args("generate_ai_audio_stem", duration_s=0.001)
        self.assertEqual(args["duration_sec"], 0.05)
        args = _args("generate_ai_audio_stem", duration_s=-3.0)
        self.assertEqual(args["duration_sec"], 0.05)

    def test_in_range_duration_passes_through_unchanged(self):
        for duration in (0.05, 0.42, 2.5, 8.0, 10.0):
            args = _args("generate_ai_audio_stem", duration_s=duration)
            self.assertEqual(args["duration_sec"], duration, duration)

    def test_non_finite_duration_rejected(self):
        for bad in (math.nan, math.inf, -math.inf):
            with self.assertRaises(ValueError, msg=repr(bad)):
                _args("generate_ai_audio_stem", duration_s=bad)


class TestSfxDurationStillClamped(unittest.TestCase):
    def test_sfx_branch_unchanged(self):
        args = _args("forge_game_sfx_batch", duration_s=1e9)
        self.assertEqual(args["duration_sec"], 10.0)
        args = _args("forge_game_sfx_batch", duration_s=0.15)
        self.assertEqual(args["duration_sec"], 0.15)


class TestTargetLufsValidated(unittest.TestCase):
    EXPORT_TOOLS = ("export_seamless_game_loop", "export_adaptive_bgm_stems")

    def test_in_range_lufs_passes_through_unchanged(self):
        for lufs in (-70.0, -16.0, -1.5, 0.0):
            for tool in self.EXPORT_TOOLS:
                args = _args(tool, target_lufs=lufs)
                self.assertEqual(args["target_lufs"], lufs, (tool, lufs))

    def test_out_of_range_lufs_rejected(self):
        for bad in (-70.1, 0.1, -100.0, 6.0, 1e9, math.nan, math.inf):
            for tool in self.EXPORT_TOOLS:
                with self.assertRaises(ValueError, msg=(tool, repr(bad))):
                    _args(tool, target_lufs=bad)


class TestGeneratePackBpmValidated(unittest.TestCase):
    def test_out_of_range_bpm_raises_before_any_socket_activity(self):
        for bad in (0, -120.0, 39.9, 240.1, 100000, math.nan, math.inf):
            with mock.patch.object(bridge, "_daw_rpc") as rpc, \
                    mock.patch.object(bridge.socket, "socket") as sock:
                with self.assertRaises(ValueError, msg=repr(bad)):
                    bridge.tcs_generate_pack(Path("/tmp/pack"), bpm=bad)
                rpc.assert_not_called()
                sock.assert_not_called()

    def test_in_range_bpm_forwarded_unchanged(self):
        for bpm in (40.0, 120.0, 240.0):
            with mock.patch.object(
                bridge, "_daw_rpc", return_value={"files": []}
            ) as rpc:
                result = bridge.tcs_generate_pack(Path("/tmp/pack"), bpm=bpm)
                rpc.assert_called_once()
                self.assertEqual(rpc.call_args.args[1]["bpm"], bpm)
                self.assertEqual(result["status"], "ok")

    def test_default_bpm_forwarded(self):
        with mock.patch.object(
            bridge, "_daw_rpc", return_value={"files": []}
        ) as rpc:
            bridge.tcs_generate_pack(Path("/tmp/pack"))
            self.assertEqual(rpc.call_args.args[1]["bpm"], 120.0)


class TestStemClampAtTransportLevel(unittest.TestCase):
    def test_mcp_transport_forwards_clamped_duration(self):
        # Direct MCP call with a wild duration: the arguments the
        # transport actually sends carry the clamped value.
        captured = {}

        def fake_rpc(url, method, params, req_id=1, timeout=15):
            captured.update(params["arguments"])
            return {}

        with mock.patch.object(bridge, "_json_rpc_http", side_effect=fake_rpc):
            bridge.try_tcs_mcp_audio(
                "x", "stem", 1e9, Path("/tmp/out.wav"),
                cfg=mock.Mock(tcs_api_url="http://127.0.0.1:8080",
                              tcs_repo_dir="/nonexistent"),
            )
        self.assertEqual(captured.get("duration_sec"), 10.0)


if __name__ == "__main__":
    unittest.main()
