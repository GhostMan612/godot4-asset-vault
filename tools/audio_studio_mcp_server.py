# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Stdio MCP server for the Godot 4 asset forge tool registry.

Runs anywhere Python 3.10+ runs and needs no third-party MCP package. Point
any MCP client at it with an absolute path — the server is rooted on its own
file location, not on the consuming repo's working directory, so all generated
assets stay in ``C:/godot4-asset-vault/generated_bundles``.

    {"command": "python",
     "args": ["C:/godot4-asset-vault/tools/audio_studio_mcp_server.py"]}

An optional stdlib HTTP JSON-RPC endpoint (``--http --port 8790``) is available
for services that cannot spawn a stdio process.
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys

from audio_studio_tools import TOOLS, call_tool

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "godot4-asset-vault-forge"
SERVER_VERSION = "2.0.0"


def _tool_listings() -> list[dict]:
    return [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["input_schema"],
        }
        for name, spec in TOOLS.items()
    ]


def handle_message(message: dict) -> dict | None:
    request_id = message.get("id")
    method = message.get("method")

    if method is None or str(method).startswith("notifications/"):
        return None

    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": _tool_listings()}
    elif method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        try:
            data = call_tool(str(name), arguments)
            # One envelope (M31): isError fires on EVERY failure, not
            # just {"status": "error"}. "backend_unavailable" is a
            # failure, and a result with no status at all is treated as
            # a failure (fail-closed) rather than silently passing.
            is_error = data.get("status", "error") != "ok"
            result = {
                "content": [{"type": "text", "text": json.dumps(data, indent=2)}],
                "isError": is_error,
            }
        except Exception as exc:
            result = {
                "content": [{"type": "text", "text": json.dumps({"status": "error", "error": str(exc)})}],
                "isError": True,
            }
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    return {"jsonrpc": "2.0", "id": request_id, "result": result}


class ForgeHTTPHandler(BaseHTTPRequestHandler):
    def _json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path.rstrip("/") in ("/health", ""):
            self._json(200, {"status": "ok", "server": SERVER_NAME, "version": SERVER_VERSION})
        elif self.path.rstrip("/") == "/tools":
            self._json(200, {"tools": _tool_listings()})
        else:
            self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path.rstrip("/") != "/mcp":
            self._json(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            message = json.loads(self.rfile.read(length).decode("utf-8"))
            response = handle_message(message)
            if response is None:
                self._json(200, {"status": "accepted"})
            else:
                self._json(200, response)
        except Exception as exc:
            self._json(500, {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": str(exc)}})

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


EXPECTED_TOOL_COUNT = 20  # Pinned deliberately (M25): bump when a tool is added.
TCS_PROBE_KEYS = {
    "tcs_repo_dir",
    "tcs_repo_exists",
    "tcs_daw_ipc",
    "tcs_daw_ipc_online",
    "tcs_api_url",
    "tcs_rest_online",
    "tcs_mcp_url",
    "tcs_mcp_online",
    "tcs_mcp_tools",
    "expected_mcp_tools",
}
FORGE_STATUS_KEYS = {"forge_root", "config", "paths", "services", "tcs", "image_backends"}


def _check(condition: bool, message: str) -> None:
    # Explicit failure, not `assert`: asserts vanish under `python -O`, so a
    # self-test built on them would pass vacuously in an optimised run (M25).
    if not condition:
        raise SystemExit(f"SELF-TEST FAILED: {message}")


def _call_payload(response: dict, label: str) -> dict:
    """Parse the JSON text payload of a tools/call result envelope."""
    _check(isinstance(response, dict), f"{label}: response is not an object")
    result = response.get("result")
    _check(isinstance(result, dict), f"{label}: response has no result object")
    content = result.get("content")
    _check(
        isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict),
        f"{label}: result content is not a single text block",
    )
    try:
        payload = json.loads(content[0].get("text", ""))
    except ValueError as exc:
        raise SystemExit(f"SELF-TEST FAILED: {label}: result text is not JSON: {exc}")
    _check(isinstance(payload, dict), f"{label}: result payload is not an object")
    return payload


def self_test() -> int:
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "forge_status", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "tcs_probe", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
    ]
    responses: dict[int, dict] = {}
    for req in requests:
        response = handle_message(req)
        _check(response is not None, f"no response for {req['method']}")
        print(json.dumps(response))
        responses[int(req["id"])] = response

    init = responses[1].get("result") or {}
    _check(
        init.get("protocolVersion") == PROTOCOL_VERSION,
        f"initialize protocolVersion is {init.get('protocolVersion')!r}, expected {PROTOCOL_VERSION!r}",
    )
    server_info = init.get("serverInfo") or {}
    _check(server_info.get("name") == SERVER_NAME, f"initialize server name is {server_info.get('name')!r}")
    _check(server_info.get("version") == SERVER_VERSION, f"initialize server version is {server_info.get('version')!r}")

    _check(responses[2].get("result") == {}, f"ping result is {responses[2].get('result')!r}, expected {{}}")

    tools = (responses[3].get("result") or {}).get("tools")
    _check(isinstance(tools, list), "tools/list result has no tools array")
    _check(
        len(tools) == EXPECTED_TOOL_COUNT,
        f"tools/list returned {len(tools)} tools, expected {EXPECTED_TOOL_COUNT}",
    )
    _check(
        {t.get("name") for t in tools} == set(TOOLS),
        "tools/list names do not match the registered TOOLS",
    )
    _check(
        all(isinstance(t, dict) and t.get("description") and t.get("inputSchema") for t in tools),
        "tools/list entry is missing a description or inputSchema",
    )

    forge = _call_payload(responses[4], "forge_status")
    _check(
        forge.get("status") == "ok",
        f"forge_status returned status {forge.get('status')!r}, expected 'ok'",
    )
    for key in sorted(FORGE_STATUS_KEYS):
        _check(key in forge, f"forge_status payload is missing key {key!r}")
    _check(
        isinstance(forge.get("tcs"), dict)
        and {"daw_ipc_online", "rest_online", "mcp_online"} <= set(forge["tcs"]),
        "forge_status tcs block is missing a transport flag",
    )

    probe = _call_payload(responses[5], "tcs_probe")
    for key in sorted(TCS_PROBE_KEYS):
        _check(key in probe, f"tcs_probe payload is missing key {key!r}")
    _check(
        isinstance(probe.get("expected_mcp_tools"), list) and len(probe["expected_mcp_tools"]) > 0,
        "tcs_probe expected_mcp_tools is empty",
    )

    unknown = responses[6].get("result") or {}
    _check(
        unknown.get("isError") is True,
        f"no_such_tool yielded isError {unknown.get('isError')!r}, expected True",
    )
    unknown_payload = _call_payload(responses[6], "no_such_tool")
    _check(
        unknown_payload.get("status") == "error",
        f"no_such_tool payload status is {unknown_payload.get('status')!r}, expected 'error'",
    )

    print(f"SELF-TEST PASSED: {len(requests)} requests, {EXPECTED_TOOL_COUNT} tools listed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="stdio/HTTP MCP server for the Godot 4 asset forge.")
    parser.add_argument("--self-test", action="store_true", help="Run an in-process protocol smoke test.")
    parser.add_argument("--http", action="store_true", help="Serve HTTP JSON-RPC at /mcp instead of stdio.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    if args.http:
        server = ThreadingHTTPServer((args.host, args.port), ForgeHTTPHandler)
        sys.stderr.write(f"Vault Forge MCP HTTP endpoint on http://{args.host}:{args.port}/mcp\n")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            response = handle_message(message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
