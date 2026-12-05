"""Strengthened MCP --self-test (M25): real checks, no bare asserts.

Two angles:
1. End-to-end: run the server as a subprocess under `python -O`, where
   `assert` statements are compiled away. A self-test built on asserts
   would pass vacuously there; this one must still exit 0 and print PASS.
2. In-process failure injection: monkeypatch handle_message so one check's
   input goes bad, and prove self_test() raises SystemExit (non-zero)
   instead of returning 0.
"""

import importlib.util
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))


def _load_server():
    spec = importlib.util.spec_from_file_location(
        "audio_studio_mcp_server", ROOT / "tools" / "audio_studio_mcp_server.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tamper(module, mutate):
    """Wrap handle_message so tools/call responses pass through mutate."""
    original = module.handle_message

    def wrapped(message):
        response = original(message)
        if message.get("method") == "tools/call" and response is not None:
            mutate(response)
        return response

    return mock.patch.object(module, "handle_message", wrapped)


def _payload_of(response):
    return json.loads(response["result"]["content"][0]["text"])


def _set_payload(response, payload):
    response["result"]["content"][0]["text"] = json.dumps(payload)


class TestSelfTestSubprocess(unittest.TestCase):
    def test_self_test_passes_under_python_O(self):
        # -O strips `assert`; the strengthened self-test must still check
        # everything and exit 0.
        proc = subprocess.run(
            [sys.executable, "-O", "tools/audio_studio_mcp_server.py", "--self-test"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0, f"stderr:\n{proc.stderr}\nstdout tail:\n{proc.stdout[-2000:]}")
        self.assertIn("SELF-TEST PASSED", proc.stdout)

    def test_self_test_passes_normally(self):
        proc = subprocess.run(
            [sys.executable, "tools/audio_studio_mcp_server.py", "--self-test"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("SELF-TEST PASSED", proc.stdout)


class TestSelfTestFailurePaths(unittest.TestCase):
    def setUp(self):
        self.server = _load_server()

    def _run_silenced(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            return self.server.self_test()

    def test_forge_status_not_ok_fails(self):
        def mutate(response):
            payload = _payload_of(response)
            if "image_backends" in payload:  # only the forge_status call
                payload["status"] = "error"
                _set_payload(response, payload)

        with _tamper(self.server, mutate):
            with self.assertRaises(SystemExit):
                self._run_silenced()

    def test_tools_list_short_fails(self):
        def mutate(response):
            response["result"]["tools"] = response["result"]["tools"][:-1]

        original = self.server.handle_message

        def wrapped(message):
            response = original(message)
            if message.get("method") == "tools/list" and response is not None:
                mutate(response)
            return response

        with mock.patch.object(self.server, "handle_message", wrapped):
            with self.assertRaises(SystemExit):
                self._run_silenced()

    def test_tcs_probe_missing_key_fails(self):
        def mutate(response):
            payload = _payload_of(response)
            if "tcs_mcp_tools" in payload:  # only the tcs_probe call
                payload.pop("tcs_mcp_tools", None)
                _set_payload(response, payload)

        with _tamper(self.server, mutate):
            with self.assertRaises(SystemExit):
                self._run_silenced()

    def test_unknown_tool_without_is_error_fails(self):
        def mutate(response):
            payload = _payload_of(response)
            if payload.get("status") == "error" and "Unknown tool" in payload.get("error", ""):
                response["result"]["isError"] = False

        with _tamper(self.server, mutate):
            with self.assertRaises(SystemExit):
                self._run_silenced()


if __name__ == "__main__":
    unittest.main()
