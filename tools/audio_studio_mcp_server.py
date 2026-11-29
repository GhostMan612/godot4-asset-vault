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
            is_error = data.get("status") == "error"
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


def self_test() -> int:
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "forge_status", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "tcs_probe", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
    ]
    for req in requests:
        response = handle_message(req)
        assert response is not None
        print(json.dumps(response))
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
