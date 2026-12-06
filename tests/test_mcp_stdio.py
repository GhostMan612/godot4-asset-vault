"""Stdout-purity gate + real-pipes stdio session test (R5, m5a/b).

The MCP server speaks newline-delimited JSON-RPC on stdout, so stdout
is the protocol channel, not a log: any stray ``print()`` — in the
server module, in a tool handler, or in an import — corrupts the
stream for every client. These tests pin that invariant two ways:

- ``TestStdoutPurityGate``: importing the server module in a fresh
  subprocess must produce exactly zero bytes on stdout.
- ``TestMcpStdioSession``: the real server spawned over real pipes
  answers a full ``initialize`` -> ``tools/list`` -> ``tools/call``
  session, one JSON object per stdout line, and exits cleanly on EOF.

The ``tools/call`` leg uses ``forge_status``: it is local-only
(readiness + refused-peer probes, no Ollama/LLM/network call) and is
the same call the server's own ``--self-test`` exercises.

Unittest, not pytest: the suite is stdlib unittest and the
test-runner decision (D12) belongs to Glenn.
"""

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "tools" / "audio_studio_mcp_server.py"

sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    # The server module does `from audio_studio_tools import ...`,
    # so tools/ must be importable when it is loaded in-process.
    sys.path.insert(0, str(ROOT / "tools"))


def _load_server():
    spec = importlib.util.spec_from_file_location(
        "audio_studio_mcp_server", SERVER
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestStdoutPurityGate(unittest.TestCase):
    def test_import_produces_zero_stdout(self):
        # m5a: importing the server module must print nothing. A
        # stray print() at import time (or in an imported tool
        # module) lands on the MCP stdio channel and breaks every
        # client that parses stdout as JSON-RPC lines.
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, 'tools'); import audio_studio_mcp_server",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")


class TestMcpStdioSession(unittest.TestCase):
    def test_initialize_tools_list_and_call_over_real_pipes(self):
        # m5b: drive the real server over real stdin/stdout pipes
        # through a full session. Every stdout line must be one
        # JSON-RPC response object — a stray print() would surface
        # here as an unparseable line or an extra line.
        server = _load_server()
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": server.PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "r5-stdio-test", "version": "0"},
                },
            },
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "forge_status", "arguments": {}},
            },
        ]
        proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(ROOT),
        )
        try:
            out, err = proc.communicate(
                input="".join(json.dumps(req) + "\n" for req in requests),
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            self.fail(f"stdio server did not answer within 120 s; stderr: {err!r}")
        self.assertEqual(proc.returncode, 0, f"server exited {proc.returncode}; stderr: {err!r}")

        lines = out.splitlines()
        self.assertEqual(len(lines), 3, f"expected 3 response lines, got {len(lines)}: {out!r}")
        responses = [json.loads(line) for line in lines]
        self.assertEqual([r["id"] for r in responses], [1, 2, 3])

        init = responses[0]["result"]
        self.assertEqual(init["protocolVersion"], server.PROTOCOL_VERSION)
        self.assertEqual(init["serverInfo"]["name"], server.SERVER_NAME)
        self.assertEqual(init["serverInfo"]["version"], server.SERVER_VERSION)

        tools = responses[1]["result"]["tools"]
        self.assertEqual(len(tools), server.EXPECTED_TOOL_COUNT)
        self.assertTrue(
            all(isinstance(t, dict) and t.get("name") and t.get("description") for t in tools),
            "tools/list entry is missing a name or description",
        )

        call = responses[2]["result"]
        self.assertIs(call["isError"], False)
        payload = json.loads(call["content"][0]["text"])
        self.assertEqual(payload["status"], "ok")
        for key in sorted(server.FORGE_STATUS_KEYS):
            self.assertIn(key, payload, f"forge_status payload is missing key {key!r}")


if __name__ == "__main__":
    unittest.main()
