"""tools/list schema snapshot + golden transcript replay (B3, b3).

Pack 9's contract CI is a ``tools/list`` snapshot test plus golden
transcript replay. The vault had the count half only:
``EXPECTED_TOOL_COUNT = 20`` pins how many tools exist, but a rename,
a dropped schema field, or a description drift in any tool shipped
silently — the count pin cannot see it. These tests pin the surface
itself:

* ``TestMcpToolsListSnapshot`` — the exact 20 tool names, descriptions
  and ``inputSchema`` JSON, against the checked-in golden
  ``tests/golden/mcp_tools_list.json``. Renaming a tool or changing a
  schema field fails this test.
* ``TestMcpTranscriptReplay`` — the six canned calls from the server's
  own ``--self-test`` (initialize, ping, tools/list, forge_status,
  tcs_probe, no_such_tool), recorded in
  ``tests/golden/mcp_transcripts.jsonl`` and replayed against
  ``handle_message`` with byte-stable expected outputs.

Regeneration is deliberate-only, never automatic: both goldens are
re-captured by ``tools/regen_goldens.py --golden mcp_tools_list``
(the ``--check`` mode, run by ``tests/test_golden_files.py`` on every
suite run, fails if the checked-in files are stale). There is no
``--update-snapshots`` auto-update path in the test itself.

Determinism notes (why replay is exact, not fuzzy):

* ``forge_status`` / ``tcs_probe`` responses depend on the forge
  config, whose ``FoundryConfig`` dataclass defaults are read from the
  environment at import time, and on peer liveness (all peers report
  offline when nothing listens on the default ports — the same
  assumption the server's own ``--self-test`` makes). The replay
  therefore runs in a fresh subprocess with the config env vars
  scrubbed (see ``_REPLAY_ENV_VARS``), so ambient env — or another
  test file importing the server first — cannot change the recorded
  responses. The subprocess re-imports the server module, so the
  scrubbed env is what bakes the config defaults.
* ``handle_message`` is deterministic for these six calls: no
  timestamps, no random ids, no dict-ordering drift (the recorded
  responses are compared as parsed JSON, so key order is irrelevant;
  the golden files themselves are written sorted-key for a readable
  diff).

Stdlib unittest only — no pytest dependency (D12 belongs to Glenn).
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "tools" / "audio_studio_mcp_server.py"
GOLDEN_DIR = ROOT / "tests" / "golden"
TOOLS_LIST_GOLDEN = GOLDEN_DIR / "mcp_tools_list.json"
TRANSCRIPTS_GOLDEN = GOLDEN_DIR / "mcp_transcripts.jsonl"

sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    # The server module does `from audio_studio_tools import ...`,
    # so tools/ must be importable when it is loaded in-process.
    sys.path.insert(0, str(ROOT / "tools"))

import importlib.util  # noqa: E402


def _load_server():
    spec = importlib.util.spec_from_file_location(
        "audio_studio_mcp_server", SERVER
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The six canned calls from the server's own self-test
# (tools/audio_studio_mcp_server.py::self_test). The test file owns
# these inputs; tools/regen_goldens.py mirrors them (Q4 convention:
# the two copies cross-check through the checked-in goldens).
TRANSCRIPT_REQUESTS = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    {"jsonrpc": "2.0", "id": 2, "method": "ping"},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "forge_status", "arguments": {}}},
    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "tcs_probe", "arguments": {}}},
    {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
]

# Every env var that can change a recorded transcript response.
# FoundryConfig dataclass defaults (studio_service/foundry_config.py)
# are read at import time, so a stray LOCAL_LLM_MODEL / VAULT_API_KEY
# in the ambient env would otherwise change forge_status's config
# block; TCS_MCP_URL is read at probe time by tcs_audio_bridge.
# tools/regen_goldens.py mirrors this list; if a new config env var
# is added, add it here and there.
REPLAY_ENV_VARS = [
    "LOCAL_LLM_URL",
    "LOCAL_LLM_MODEL",
    "OLLAMA_NUM_CTX",
    "OLLAMA_NUM_PREDICT",
    "OLLAMA_SEED",
    "OLLAMA_TEMPERATURE",
    "OLLAMA_TOP_P",
    "OLLAMA_KEEP_ALIVE",
    "OLLAMA_MAX_BRIEF_CHARS",
    "TCS_REPO_DIR",
    "TCS_API_URL",
    "TCS_DAW_HOST",
    "TCS_DAW_PORT",
    "COMFYUI_URL",
    "IMAGE_BACKEND",
    "VAULT_API_HOST",
    "VAULT_API_PORT",
    "VAULT_API_KEY",
    "TCS_MCP_URL",
]

# Subprocess replay driver: runs in a fresh interpreter with the
# config env scrubbed, replays the recorded requests through
# handle_message, and exits non-zero naming the first mismatch.
# Kept as a module-level string (not a file) so the golden dir holds
# data only; the driver is test code, not a fixture.
_REPLAY_DRIVER = r"""
import json, sys
from pathlib import Path
ROOT = Path(sys.argv[1])
TRANSCRIPTS = Path(sys.argv[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import audio_studio_mcp_server as server
lines = TRANSCRIPTS.read_text(encoding="utf-8").splitlines()
if not lines:
    print("no transcript lines recorded")
    sys.exit(1)
for index, line in enumerate(lines):
    entry = json.loads(line)
    request, expected = entry["request"], entry["response"]
    actual = server.handle_message(request)
    if actual != expected:
        print(f"transcript {index} ({request.get('method')!r} id={request.get('id')!r}) mismatch:")
        print("  expected:", json.dumps(expected, sort_keys=True))
        print("  actual:  ", json.dumps(actual, sort_keys=True))
        sys.exit(1)
print(f"replayed {len(lines)} transcripts OK")
"""


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _load_transcripts(path):
    entries = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            assert set(entry) == {"request", "response"}, (
                f"{path}:{lineno}: transcript line must have exactly "
                f"'request' and 'response' keys, got {sorted(entry)}"
            )
            entries.append(entry)
    return entries


class TestMcpToolsListSnapshot(unittest.TestCase):
    def test_snapshot_matches_tool_listings(self):
        # b3: the exact 20 tool names + descriptions + inputSchema
        # JSON. A rename, a dropped field, or a description drift
        # fails here; the count pin alone cannot see any of those.
        server = _load_server()
        golden = _load_json(TOOLS_LIST_GOLDEN)
        self.assertEqual(
            set(golden), {"tools"},
            f"snapshot file must hold exactly a 'tools' list, got {sorted(golden)}",
        )
        self.assertEqual(golden["tools"], server._tool_listings())

    def test_snapshot_shape_and_count_pin(self):
        # The snapshot is the schema pin; EXPECTED_TOOL_COUNT stays
        # as the count pin alongside it (B3 acceptance).
        server = _load_server()
        golden = _load_json(TOOLS_LIST_GOLDEN)
        tools = golden["tools"]
        self.assertEqual(len(tools), server.EXPECTED_TOOL_COUNT)
        self.assertEqual(server.EXPECTED_TOOL_COUNT, 20)
        self.assertEqual(
            [t["name"] for t in tools], list(server.TOOLS),
            "snapshot order must match TOOLS registration order",
        )
        self.assertEqual({t["name"] for t in tools}, set(server.TOOLS))
        for entry in tools:
            self.assertEqual(
                set(entry), {"name", "description", "inputSchema"},
                f"tool {entry.get('name')!r} has unexpected snapshot keys",
            )
            self.assertIsInstance(entry["description"], str)
            self.assertTrue(entry["description"], f"tool {entry['name']!r} has an empty description")
            schema = entry["inputSchema"]
            self.assertIsInstance(schema, dict)
            self.assertEqual(schema.get("type"), "object")
            self.assertIsInstance(schema.get("properties"), dict)


class TestMcpTranscriptReplay(unittest.TestCase):
    def test_transcripts_cover_the_self_test_calls(self):
        entries = _load_transcripts(TRANSCRIPTS_GOLDEN)
        self.assertEqual(len(entries), 6, "expected the six self-test calls")
        self.assertEqual(
            [e["request"] for e in entries], TRANSCRIPT_REQUESTS,
            "recorded requests must be exactly the six self-test calls, in order",
        )
        self.assertEqual(
            [e["response"].get("id") for e in entries], [1, 2, 3, 4, 5, 6],
        )

    def test_replay_produces_recorded_responses(self):
        # b3: replay in a fresh interpreter with the config env
        # scrubbed (see the module docstring) — ambient env must not
        # change the recorded responses.
        env = {k: v for k, v in os.environ.items() if k not in REPLAY_ENV_VARS}
        proc = subprocess.run(
            [sys.executable, "-c", _REPLAY_DRIVER, str(ROOT), str(TRANSCRIPTS_GOLDEN)],
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
            cwd=str(ROOT),
        )
        self.assertEqual(
            proc.returncode, 0,
            f"transcript replay failed:\nstdout: {proc.stdout}\nstderr: {proc.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
