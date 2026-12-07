"""Tests for R7 (M3): MCP --http auth + bind guard.

- ForgeHTTPHandler honours the effective key with the same
  X-Vault-API-Key / Authorization: Bearer shape as the REST API
  (M21/R4), compared with hmac.compare_digest; /health stays open,
  /tools and POST /mcp require the key when one is set.
- With no VAULT_API_KEY, main() mints a random per-session token
  (Track 12 amendment), prints it once to stderr, and writes it to
  a 0600 file under generated_bundles/ (vault-owned, gitignored).
- Binding a non-localhost address with no VAULT_API_KEY warns
  (M21 shape); the localhost default binds 127.0.0.1 with no
  warning. With VAULT_API_KEY set, a non-localhost bind does not
  warn.
- Accepted sockets carry a timeout, so an idle peer is dropped
  instead of holding a server thread indefinitely.

No Origin/Host gate is tested here: that is B1, gated on Glenn's
decision D18, and deliberately out of scope for R7.
"""

import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_mcp_server as mcp_server
from audio_studio_mcp_server import ForgeHTTPHandler, ForgeHTTPServer

TOKEN_FILE = mcp_server.SESSION_TOKEN_FILE
TEST_KEY = "test-key-123"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _LiveServerMixin:
    """Spin up a real ForgeHTTPServer on an ephemeral loopback port."""

    api_key = TEST_KEY

    @classmethod
    def setUpClass(cls):
        cls._old_key = ForgeHTTPHandler.api_key
        ForgeHTTPHandler.api_key = cls.api_key
        cls._server = ForgeHTTPServer(("127.0.0.1", 0), ForgeHTTPHandler)
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(
            target=cls._server.serve_forever, daemon=True
        )
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        ForgeHTTPHandler.api_key = cls._old_key
        cls._server.shutdown()
        cls._server.server_close()

    def _request(self, method, path, headers=None, body=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers=headers or {},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _ping(self, headers=None):
        return self._request(
            "POST",
            "/mcp",
            headers=headers,
            body=json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": "ping"}
            ).encode("utf-8"),
        )


class McpHttpAuthTests(_LiveServerMixin, unittest.TestCase):
    def test_post_mcp_without_key_is_401(self):
        code, payload = self._ping()
        self.assertEqual(code, 401)
        self.assertEqual(payload["error"], "unauthorized")

    def test_post_mcp_with_header_key_is_200(self):
        code, payload = self._ping({"X-Vault-API-Key": TEST_KEY})
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["result"], {})

    def test_post_mcp_with_bearer_is_200(self):
        code, payload = self._ping(
            {"Authorization": f"Bearer {TEST_KEY}"}
        )
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["result"], {})

    def test_post_mcp_with_wrong_key_is_401(self):
        code, _ = self._ping({"X-Vault-API-Key": "nope"})
        self.assertEqual(code, 401)
        code, _ = self._ping({"Authorization": "Bearer nope"})
        self.assertEqual(code, 401)

    def test_health_stays_open(self):
        code, payload = self._request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(payload["status"], "ok")

    def test_tools_requires_key(self):
        code, _ = self._request("GET", "/tools")
        self.assertEqual(code, 401)
        code, payload = self._request(
            "GET", "/tools", {"X-Vault-API-Key": TEST_KEY}
        )
        self.assertEqual(code, 200, payload)
        self.assertEqual(
            len(payload["tools"]), mcp_server.EXPECTED_TOOL_COUNT
        )

    def test_constant_time_compare(self):
        """R7/R4: the key is compared via hmac.compare_digest — a
        wrong key sharing a long prefix with the real key (the
        timing-attack case a naive == leaks) -> 401, the right key
        -> 200, over both the header and Bearer shapes."""
        with mock.patch.object(
            mcp_server.hmac,
            "compare_digest",
            wraps=mcp_server.hmac.compare_digest,
        ) as spy:
            code, _ = self._ping({"X-Vault-API-Key": "test-key-124"})
            self.assertEqual(code, 401)
            code, _ = self._ping({"Authorization": "Bearer test-key-124"})
            self.assertEqual(code, 401)
            self.assertTrue(spy.called)
            code, _ = self._ping({"X-Vault-API-Key": TEST_KEY})
            self.assertEqual(code, 200)
            code, _ = self._ping({"Authorization": f"Bearer {TEST_KEY}"})
            self.assertEqual(code, 200)


class McpHttpNoKeyOpenTests(_LiveServerMixin, unittest.TestCase):
    api_key = ""

    def test_post_mcp_without_key_is_open_when_no_key_set(self):
        code, payload = self._ping()
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["result"], {})


class McpHttpSecurityHeadersTests(_LiveServerMixin, unittest.TestCase):
    """A2: no stdlib Server banner, nosniff on every MCP --http
    response — live server on an ephemeral loopback port (never
    8790): /health (GET), /tools (GET), and POST /mcp (ping)."""

    def _raw(self, method, path, headers=None, body=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers=headers or {},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, exc.read()

    def _assert_banner_and_nosniff(self, headers):
        server = headers.get("Server")
        self.assertIsNotNone(server, "no Server header on response")
        self.assertNotIn("Python/", server)
        self.assertNotIn("BaseHTTP", server)
        self.assertEqual(server, mcp_server.SERVER_NAME)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_health_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body.decode("utf-8"))["status"], "ok")
        self._assert_banner_and_nosniff(headers)

    def test_tools_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw(
            "GET", "/tools", {"X-Vault-API-Key": TEST_KEY}
        )
        self.assertEqual(code, 200, body)
        self.assertEqual(
            len(json.loads(body.decode("utf-8"))["tools"]),
            mcp_server.EXPECTED_TOOL_COUNT,
        )
        self._assert_banner_and_nosniff(headers)

    def test_mcp_ping_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw(
            "POST",
            "/mcp",
            {"X-Vault-API-Key": TEST_KEY},
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8"),
        )
        self.assertEqual(code, 200, body)
        self.assertEqual(
            json.loads(body.decode("utf-8"))["result"], {}
        )
        self._assert_banner_and_nosniff(headers)

    def test_error_json_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw(
            "GET", "/no-such-route", {"X-Vault-API-Key": TEST_KEY}
        )
        self.assertEqual(code, 404)
        self.assertEqual(
            json.loads(body.decode("utf-8"))["error"], "not_found"
        )
        self._assert_banner_and_nosniff(headers)


class SessionTokenTests(unittest.TestCase):
    def tearDown(self):
        TOKEN_FILE.unlink(missing_ok=True)

    def _resolve_no_env_key(self):
        env = dict(os.environ)
        env.pop("VAULT_API_KEY", None)
        with mock.patch.dict(os.environ, env, clear=True):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                key, token_file, is_session = (
                    mcp_server._resolve_http_api_key()
                )
            return key, token_file, is_session, buf.getvalue()

    def test_mints_random_token_printed_once_and_written_0600(self):
        key, token_file, is_session, stderr = self._resolve_no_env_key()
        self.assertTrue(is_session)
        self.assertEqual(token_file, TOKEN_FILE)
        # Printed exactly once to stderr, and the printed token is
        # the key.
        self.assertEqual(stderr.count(key), 1)
        self.assertIn("session token", stderr)
        self.assertTrue(TOKEN_FILE.is_file())
        self.assertEqual(TOKEN_FILE.read_text(encoding="utf-8").strip(), key)
        self.assertEqual(oct(TOKEN_FILE.stat().st_mode & 0o777), "0o600")

    def test_two_mints_differ(self):
        key1, _, _, _ = self._resolve_no_env_key()
        key2, _, _, _ = self._resolve_no_env_key()
        self.assertNotEqual(key1, key2)

    def test_configured_key_wins_no_file_no_print(self):
        env = dict(os.environ, VAULT_API_KEY="configured-key")
        with mock.patch.dict(os.environ, env, clear=True):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                key, token_file, is_session = (
                    mcp_server._resolve_http_api_key()
                )
        self.assertEqual(key, "configured-key")
        self.assertIsNone(token_file)
        self.assertFalse(is_session)
        self.assertEqual(buf.getvalue(), "")
        self.assertFalse(TOKEN_FILE.exists())


class SocketTimeoutTests(_LiveServerMixin, unittest.TestCase):
    def test_idle_connection_is_dropped(self):
        # Patch the timeout short for the test; the live server
        # accepts with it, then the handler blocks reading the
        # half-sent request and the socket timeout fires.
        with mock.patch.object(
            mcp_server, "SOCKET_TIMEOUT_SECONDS", 0.2
        ):
            sock = socket.create_connection(
                ("127.0.0.1", self.port), timeout=5
            )
            try:
                sock.sendall(b"GET /health HTTP/1.1\r\n")
                sock.settimeout(5)
                deadline = time.time() + 5
                closed = False
                while time.time() < deadline:
                    try:
                        chunk = sock.recv(4096)
                    except socket.timeout:
                        continue
                    if chunk == b"":
                        closed = True
                        break
                self.assertTrue(
                    closed,
                    "idle connection was not dropped after the socket timeout",
                )
            finally:
                sock.close()


class McpHttpBindSubprocessTests(unittest.TestCase):
    """End-to-end: spawn the real server, read its stderr, drive it."""

    def setUp(self):
        self._procs = []

    def tearDown(self):
        for proc in self._procs:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        TOKEN_FILE.unlink(missing_ok=True)

    def _spawn(self, extra_args, env_extra=None):
        env = dict(os.environ)
        env.pop("VAULT_API_KEY", None)
        env.update(env_extra or {})
        port = _free_port()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-u",
                "tools/audio_studio_mcp_server.py",
                "--http",
                "--port",
                str(port),
                *extra_args,
            ],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self._procs.append(proc)
        lines = []
        deadline = time.time() + 20
        listening = None
        while time.time() < deadline:
            line = proc.stderr.readline()
            if not line:
                break
            lines.append(line)
            if "MCP HTTP endpoint on http://" in line:
                listening = line
                break
        self.assertIsNotNone(
            listening, f"server did not start; stderr so far: {lines!r}"
        )
        return proc, port, lines

    def _get(self, port, path, headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}", headers=headers or {}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _post_ping(self, port, headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": "ping"}
            ).encode("utf-8"),
            headers=headers or {},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_non_localhost_without_key_warns_and_token_authenticates(self):
        proc, port, lines = self._spawn(["--host", "0.0.0.0"])
        blob = "".join(lines)
        self.assertIn("WARNING: binding a non-localhost address", blob)
        self.assertIn("session token", blob)
        token = None
        for line in lines:
            if line.startswith(
                "Vault Forge MCP --http session token "
            ):
                token = line.rsplit(": ", 1)[-1].strip()
        self.assertTrue(token, blob)
        # The minted token authenticates; without it, 401.
        code, _ = self._post_ping(port)
        self.assertEqual(code, 401)
        code, payload = self._post_ping(
            port, {"X-Vault-API-Key": token}
        )
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["result"], {})
        # Token file on disk matches the printed token, mode 0600.
        self.assertTrue(TOKEN_FILE.is_file())
        self.assertEqual(
            TOKEN_FILE.read_text(encoding="utf-8").strip(), token
        )
        self.assertEqual(oct(TOKEN_FILE.stat().st_mode & 0o777), "0o600")

    def test_localhost_default_binds_loopback_with_no_warning(self):
        proc, port, lines = self._spawn([])
        blob = "".join(lines)
        self.assertIn("http://127.0.0.1:", blob)
        self.assertNotIn("WARNING", blob)
        code, payload = self._get(port, "/health")
        self.assertEqual(code, 200)
        self.assertEqual(payload["status"], "ok")

    def test_non_localhost_with_configured_key_does_not_warn(self):
        proc, port, lines = self._spawn(
            ["--host", "0.0.0.0"],
            env_extra={"VAULT_API_KEY": "configured-key"},
        )
        blob = "".join(lines)
        self.assertNotIn("WARNING", blob)
        self.assertNotIn("session token", blob)
        code, _ = self._post_ping(port)
        self.assertEqual(code, 401)
        code, payload = self._post_ping(
            port, {"Authorization": "Bearer configured-key"}
        )
        self.assertEqual(code, 200, payload)


if __name__ == "__main__":
    unittest.main()
