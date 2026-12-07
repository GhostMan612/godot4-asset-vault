# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.

"""Stdio MCP server for the Godot 4 asset forge tool registry.

Runs anywhere Python 3.10+ runs and needs no third-party MCP package. Point
any MCP client at it with an absolute path — the server is rooted on its own
file location, not on the consuming repo's working directory, so all generated
assets stay under ``<repo>/generated_bundles`` on any platform.

    {"command": "python",
     "args": ["/path/to/godot4-asset-vault/tools/audio_studio_mcp_server.py"]}

An optional stdlib HTTP JSON-RPC endpoint (``--http --port 8790``) is available
for services that cannot spawn a stdio process. It is a single-shot
request/response POST (m24): one JSON-RPC message in, one JSON-RPC
message out — not MCP streamable HTTP (no SSE, no session), so a
spec-compliant streamable-HTTP client will not interoperate with it.
Request bodies are capped at 1 MiB (m22), like the REST API. The
endpoint is authenticated (R7): ``VAULT_API_KEY`` via ``X-Vault-API-Key``
or ``Authorization: Bearer``, ``/health`` open; with no key configured
a random per-session token is minted at startup, printed once to
stderr and written to a 0600 file under ``generated_bundles/``.
"""

from __future__ import annotations

import argparse
import hmac
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
from pathlib import Path
import sys
import threading
import urllib.parse

from audio_studio_tools import TOOLS, call_tool
from studio_service.path_sandbox import resolve_default_output_dir, resolve_vault_root

# W3: ROOT honours VAULT_ROOT like the other forge modules (see
# tools/audio_studio_tools.py); the per-session HTTP token is a default
# output, so it follows VAULT_OUTPUT_DIR / VAULT_ROOT instead of landing
# next to the exe under a frozen build.
ROOT = resolve_vault_root(Path(__file__).resolve().parent.parent)

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "godot4-asset-vault-forge"
SERVER_VERSION = "2.0.0"

# m22/P45: caps on what one peer can make the server read. The stdio
# loop used to iterate sys.stdin with no line limit (one huge line
# was read whole into memory); the HTTP handler read an unbounded
# Content-Length. Both caps are 1 MiB, matching the REST API (P32).
MAX_STDIO_LINE_BYTES = 1024 * 1024
MAX_HTTP_BODY_BYTES = 1024 * 1024

# R7 (M3): a trickling client used to hold a ThreadingHTTPServer
# thread indefinitely — no socket timeout at all. Every accepted
# connection gets this per-operation timeout, so an idle peer is
# dropped instead of parking a thread forever.
SOCKET_TIMEOUT_SECONDS = 30.0

# R13 (M6): bounded worker pool for tools/call. The stdio server
# used to run every tools/call synchronously on the reader thread,
# so one slow call (e.g. generate_cue_sheet against a black-holed
# Ollama, 180 s urlopen timeout) blocked ping for the full call.
# tools/call now runs on this pool; initialize/ping/tools/list are
# still answered inline on the reader thread. Responses are keyed
# by id and may arrive out of order (JSON-RPC 2.0 permits this).
MCP_WORKER_THREADS = 4

# R7 (Track 12 amendment): per-session token file. The amendment
# leaves the location open; the vault-owned generated_bundles/ dir
# (gitignored) is the choice — the token lives next to the bundles
# the endpoint produces, never in the repo tree proper.
SESSION_TOKEN_FILE = resolve_default_output_dir(ROOT) / ".mcp_http_token"


def _resolve_http_api_key() -> tuple[str, Path | None, bool]:
    """Resolve the ``--http`` auth key (R7, Track 12 amendment).

    ``VAULT_API_KEY`` wins when set. Otherwise mint a random
    per-session token, print it once to stderr, and write it to a
    0600 file (``SESSION_TOKEN_FILE``) so a local client can read it
    without scraping stderr. ``--http`` is never unauthenticated by
    default. Returns ``(key, token_file_or_None, is_session_token)``;
    ``token_file`` is None when the configured key is used or the
    file write failed (the token is still printed to stderr then).
    """
    configured = os.environ.get("VAULT_API_KEY", "")
    if configured:
        return configured, None, False
    token = secrets.token_urlsafe(32)
    sys.stderr.write(
        "Vault Forge MCP --http session token (no VAULT_API_KEY set): "
        f"{token}\n"
    )
    try:
        SESSION_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        SESSION_TOKEN_FILE.write_text(token + "\n", encoding="utf-8")
        os.chmod(SESSION_TOKEN_FILE, 0o600)
    except OSError as exc:
        sys.stderr.write(
            f"WARNING: could not write session token file {SESSION_TOKEN_FILE}: {exc}\n"
        )
        return token, None, True
    return token, SESSION_TOKEN_FILE, True


def _tool_listings() -> list[dict]:
    return [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["input_schema"],
        }
        for name, spec in TOOLS.items()
    ]


def handle_message(message: object) -> dict | None:
    # R3 (M1): a non-object line (JSON array / string / number) used to
    # crash the stdio server with AttributeError on message.get("id");
    # answer JSON-RPC -32600 Invalid Request instead, and the server
    # keeps serving the lines after it.
    if not isinstance(message, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid Request: expected a JSON-RPC object"},
        }

    # R3 (m6): a request without an "id" is a notification (JSON-RPC
    # 2.0 §4.1) — the server MUST NOT reply, not even with id: null.
    if "id" not in message:
        return None

    request_id = message.get("id")
    method = message.get("method")

    if method is None or str(method).startswith("notifications/"):
        return None

    # R3 (M1): truthy non-dict params (e.g. params:[1]) used to crash
    # on params.get("name"); params here are always an object.
    params = message.get("params")
    if params is not None and not isinstance(params, dict):
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32600, "message": "Invalid Request: params must be an object"},
        }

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


class ForgeHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer with a per-connection socket timeout (R7).

    ``get_request`` stamps every accepted socket with
    ``SOCKET_TIMEOUT_SECONDS`` so a trickling/idle peer is dropped
    instead of holding a server thread indefinitely (M3 secondary).
    """

    def get_request(self):  # type: ignore[override]
        sock, addr = super().get_request()
        sock.settimeout(SOCKET_TIMEOUT_SECONDS)
        return sock, addr


class ForgeHTTPHandler(BaseHTTPRequestHandler):
    # Set by main(): the effective --http key (configured VAULT_API_KEY
    # or the minted per-session token). "" = no auth (only reachable
    # when main() is bypassed, e.g. in tests).
    api_key: str = ""

    def version_string(self) -> str:
        # A2: suppress the stdlib Server banner — no Python version
        # leaks on any response (the default is
        # "BaseHTTP/0.6 Python/3.12.3"); the product name carries no
        # runtime version.
        return SERVER_NAME

    def _send_security_headers(self) -> None:
        # A2: X-Content-Type-Options: nosniff on every response.
        self.send_header("X-Content-Type-Options", "nosniff")

    def _require_auth(self) -> bool:
        """Opt-in API key (R7, M3): same shape as the REST API
        (M21/R4) — ``X-Vault-API-Key: <key>`` or
        ``Authorization: Bearer <key>``; ``/health`` stays open for
        liveness probes. Compared with ``hmac.compare_digest``.
        Returns True when the request may proceed."""
        if not self.api_key:
            return True
        if urllib.parse.urlparse(self.path).path.rstrip("/") in ("/health", ""):
            return True
        header = (self.headers.get("X-Vault-API-Key") or "").strip()
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            auth = auth[7:].strip()
        if hmac.compare_digest(
            header.encode("utf-8"), self.api_key.encode("utf-8")
        ) or hmac.compare_digest(
            auth.encode("utf-8"), self.api_key.encode("utf-8")
        ):
            return True
        self._json(401, {"error": "unauthorized"})
        return False

    def _json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if not self._require_auth():
            return
        if self.path.rstrip("/") in ("/health", ""):
            self._json(200, {"status": "ok", "server": SERVER_NAME, "version": SERVER_VERSION})
        elif self.path.rstrip("/") == "/tools":
            self._json(200, {"tools": _tool_listings()})
        else:
            self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if not self._require_auth():
            return
        if self.path.rstrip("/") != "/mcp":
            self._json(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            # m22/P45: same 1 MiB body cap as the REST API (P32) — an
            # unbounded rfile.read() lets one request exhaust memory.
            if length > MAX_HTTP_BODY_BYTES:
                self._json(413, {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": "request body exceeds 1 MiB"}})
                return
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
FORGE_STATUS_KEYS = {"config", "paths", "services", "tcs", "image_backends", "warnings"}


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


def _write_response(out_stream, write_lock, response) -> None:
    """Write one JSON-RPC response line (R13).

    The writer is shared by the reader thread (inline answers) and
    the worker pool (tools/call answers), so every write+flush is
    serialized under ``write_lock`` — two threads must never
    interleave bytes on the same stdout line.
    """
    with write_lock:
        out_stream.write(json.dumps(response) + "\n")
        out_stream.flush()


def _run_tools_call(message, out_stream, write_lock) -> None:
    """Worker-thread body for one tools/call request (R13).

    Same answer shape as the inline path (handle_message, -32603
    on an unexpected raise, no reply for a notification), written
    under the writer lock so the response lands as one clean line.
    """
    try:
        response = handle_message(message)
    except Exception as exc:
        request_id = message.get("id") if isinstance(message, dict) else None
        response = {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32603, "message": f"Internal error: {exc}"},
        }
    if response is not None:
        _write_response(out_stream, write_lock, response)


def _serve_stdio(in_stream, out_stream) -> None:
    """Serve newline-delimited JSON-RPC from ``in_stream`` (m22/P45).

    Each request line is capped at MAX_STDIO_LINE_BYTES: a longer line
    is drained to its newline and answered with a -32700 parse error
    instead of being read whole into memory, and the server keeps
    serving the lines after it.

    R13 (M6): ``tools/call`` is dispatched to a bounded worker pool
    (``MCP_WORKER_THREADS``) so a slow call cannot block the reader
    thread; ``initialize``/``ping``/``tools/list`` (and errors) are
    answered inline. Responses carry their request ``id`` and may
    arrive out of order. On EOF the pool is drained — in-flight
    calls complete and their responses are written — before the
    server exits, so a slow call is never cut off by stdin closing.
    """
    write_lock = threading.Lock()
    with ThreadPoolExecutor(
        max_workers=MCP_WORKER_THREADS, thread_name_prefix="mcp-worker"
    ) as executor:
        while True:
            chunk = in_stream.readline(MAX_STDIO_LINE_BYTES + 1)
            if not chunk:
                return
            if len(chunk) > MAX_STDIO_LINE_BYTES and not chunk.endswith("\n"):
                while chunk and not chunk.endswith("\n"):
                    chunk = in_stream.readline(MAX_STDIO_LINE_BYTES + 1)
                response = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: request line exceeds {MAX_STDIO_LINE_BYTES} bytes"},
                }
                _write_response(out_stream, write_lock, response)
                continue
            line = chunk.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                # R13: only tools/call with an id leaves the reader
                # thread. A notification (no id) has no reply to
                # write, so it is handled inline like everything
                # else; handle_message returns None for it.
                if (
                    isinstance(message, dict)
                    and message.get("method") == "tools/call"
                    and "id" in message
                ):
                    executor.submit(_run_tools_call, message, out_stream, write_lock)
                    continue
                # R3 (M1): handle_message used to sit outside any
                # try/except, so one unexpected raise killed the server
                # mid-stream; answer -32603 and keep serving instead.
                try:
                    response = handle_message(message)
                except Exception as exc:
                    request_id = message.get("id") if isinstance(message, dict) else None
                    response = {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {"code": -32603, "message": f"Internal error: {exc}"},
                    }
            if response is not None:
                _write_response(out_stream, write_lock, response)


def main() -> int:
    parser = argparse.ArgumentParser(description="stdio/HTTP MCP server for the Godot 4 asset forge.")
    parser.add_argument("--self-test", action="store_true", help="Run an in-process protocol smoke test.")
    parser.add_argument(
        "--http",
        action="store_true",
        # m24: single-shot JSON-RPC POST, not MCP streamable HTTP.
        help="Serve single-shot HTTP JSON-RPC at /mcp instead of stdio (not MCP streamable HTTP: no SSE, no session).",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    if args.http:
        # R7 (M3, Track 12 amendment): --http is never unauthenticated
        # by default — VAULT_API_KEY when set, else a minted
        # per-session token (printed once to stderr, 0600 file).
        api_key, _token_file, _is_session = _resolve_http_api_key()
        if args.host not in ("127.0.0.1", "localhost", "::1") and not os.environ.get("VAULT_API_KEY"):
            # Binding a LAN/wildcard address with no configured key
            # (M21 shape): warn — the endpoint is guarded only by
            # the ephemeral per-session token, not a configured key.
            print(
                "WARNING: binding a non-localhost address with no VAULT_API_KEY "
                "set — the MCP --http endpoint is guarded only by the "
                "per-session token printed above. Set VAULT_API_KEY or bind "
                "127.0.0.1.",
                file=sys.stderr,
            )
        ForgeHTTPHandler.api_key = api_key
        server = ForgeHTTPServer((args.host, args.port), ForgeHTTPHandler)
        sys.stderr.write(f"Vault Forge MCP HTTP endpoint on http://{args.host}:{args.port}/mcp\n")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    _serve_stdio(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
