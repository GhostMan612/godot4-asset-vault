"""Tests for P32 (M21, m20, m21, m22): REST auth, bind, caps, output_dir.

- forge_status discloses no local paths or service URLs and never
  the API key itself (only whether one is set).
- Opt-in VAULT_API_KEY: /api/v1/* returns 401 without it when set,
  200 with X-Vault-API-Key or Authorization: Bearer; /health stays
  open.
- Bodies over 1 MiB return 413, not 500.
- output_dir is honoured on the asset endpoints (sandboxed; escapes
  are 422); the download URL is only advertised under BUNDLES_DIR.
- The server binds the configured host/port (subprocess smoke test).
- try_tcs_rest_audio rejects over-cap responses instead of
  buffering them.
"""

import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from studio_service import forge_pipeline
from studio_service import tcs_audio_bridge as tcs_bridge
from studio_service import vault_rest_api
from studio_service.foundry_config import FoundryConfig


def _cfg(**overrides):
    return dataclasses.replace(FoundryConfig(), **overrides)


class ForgeStatusPrivacyTests(unittest.TestCase):
    def test_no_local_paths_or_urls(self):
        status = forge_pipeline.forge_status(_cfg())
        self.assertEqual(status["status"], "ok")
        self.assertNotIn("forge_root", status)
        self.assertNotIn("default_output", status)
        config = status["config"]
        for key in (
            "tcs_repo_dir",
            "ollama_url",
            "tcs_api_url",
            "comfyui_url",
            "vault_api_key",
        ):
            self.assertNotIn(key, config, key)
        for key in (
            "tcs_repo_dir_exists",
            "vault_api_key_set",
        ):
            self.assertIn(key, config, key)
        self.assertFalse(config["vault_api_key_set"])
        # No raw filesystem path anywhere in the public config.
        for value in config.values():
            if isinstance(value, str):
                self.assertNotIn(":\\", value)
                self.assertFalse(value.startswith("/"), value)

    def test_api_key_reported_only_as_set(self):
        status = forge_pipeline.forge_status(
            _cfg(vault_api_key="super-secret-value")
        )
        self.assertTrue(status["config"]["vault_api_key_set"])
        self.assertNotIn("super-secret-value", json.dumps(status))


class RestAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="vault_rest_auth_")
        cls._bundles = Path(cls._tmp.name) / "bundles"
        cls._bundles.mkdir()
        cls._patcher = mock.patch.object(
            vault_rest_api, "BUNDLES_DIR", cls._bundles
        )
        cls._patcher.start()
        cls._server = ThreadingHTTPServer(
            ("127.0.0.1", 0), vault_rest_api.VaultAPIHandler
        )
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(
            target=cls._server.serve_forever, daemon=True
        )
        cls._thread.start()
        cls._old_key = vault_rest_api.VaultAPIHandler.api_key
        vault_rest_api.VaultAPIHandler.api_key = "test-key-123"

    @classmethod
    def tearDownClass(cls):
        vault_rest_api.VaultAPIHandler.api_key = cls._old_key
        cls._server.shutdown()
        cls._server.server_close()
        cls._patcher.stop()
        cls._tmp.cleanup()

    def _get(self, path, headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", headers=headers or {}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_status_without_key_is_401(self):
        code, payload = self._get("/api/v1/forge/status")
        self.assertEqual(code, 401)
        self.assertEqual(payload["status"], "error")

    def test_status_with_header_key_is_200(self):
        code, payload = self._get(
            "/api/v1/forge/status", {"X-Vault-API-Key": "test-key-123"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(payload["status"], "ok")

    def test_status_with_bearer_is_200(self):
        code, payload = self._get(
            "/api/v1/forge/status",
            {"Authorization": "Bearer test-key-123"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(payload["status"], "ok")

    def test_status_with_wrong_key_is_401(self):
        code, _ = self._get(
            "/api/v1/forge/status", {"X-Vault-API-Key": "nope"}
        )
        self.assertEqual(code, 401)

    def test_constant_time_compare_wrong_key_401_right_key_200(self):
        """R4: _require_auth compares via hmac.compare_digest; a wrong
        key (including one sharing a long prefix with the real key, the
        timing-attack case a naive == leaks) -> 401, the right key
        -> 200, over both the header and Bearer shapes."""
        with mock.patch.object(
            vault_rest_api.hmac,
            "compare_digest",
            wraps=vault_rest_api.hmac.compare_digest,
        ) as spy:
            code, _ = self._get(
                "/api/v1/forge/status",
                {"X-Vault-API-Key": "test-key-124"},
            )
            self.assertEqual(code, 401)
            code, _ = self._get(
                "/api/v1/forge/status",
                {"Authorization": "Bearer test-key-124"},
            )
            self.assertEqual(code, 401)
            self.assertTrue(spy.called)
            code, payload = self._get(
                "/api/v1/forge/status",
                {"X-Vault-API-Key": "test-key-123"},
            )
            self.assertEqual(code, 200)
            self.assertEqual(payload["status"], "ok")
            code, payload = self._get(
                "/api/v1/forge/status",
                {"Authorization": "Bearer test-key-123"},
            )
            self.assertEqual(code, 200)
            self.assertEqual(payload["status"], "ok")

    def test_health_stays_open(self):
        code, payload = self._get("/health")
        self.assertEqual(code, 200)
        self.assertEqual(payload["status"], "ok")


class RestSecurityHeadersTests(unittest.TestCase):
    """A2: no stdlib Server banner, nosniff on every response.

    Live server on an ephemeral loopback port (never 8787/8790):
    /health (JSON), a 404 JSON response, and a file download
    (_send_file) all carry the static product banner with no
    Python/ token and X-Content-Type-Options: nosniff.
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="vault_rest_a2_")
        cls._bundles = Path(cls._tmp.name) / "bundles"
        cls._bundles.mkdir()
        (cls._bundles / "a2_probe.zip").write_bytes(b"PK\x03\x04probe")
        cls._patcher = mock.patch.object(
            vault_rest_api, "BUNDLES_DIR", cls._bundles
        )
        cls._patcher.start()
        cls._server = ThreadingHTTPServer(
            ("127.0.0.1", 0), vault_rest_api.VaultAPIHandler
        )
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(
            target=cls._server.serve_forever, daemon=True
        )
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        cls._patcher.stop()
        cls._tmp.cleanup()

    def _raw(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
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
        self.assertEqual(server, vault_rest_api.SERVER_BANNER)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_health_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw("/health")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body.decode("utf-8"))["status"], "ok")
        self._assert_banner_and_nosniff(headers)

    def test_error_json_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw("/no-such-route")
        self.assertEqual(code, 404)
        self.assertEqual(json.loads(body.decode("utf-8"))["status"], "error")
        self._assert_banner_and_nosniff(headers)

    def test_file_download_has_suppressed_banner_and_nosniff(self):
        code, headers, body = self._raw("/api/v1/bundles/a2_probe.zip")
        self.assertEqual(code, 200)
        self.assertEqual(body, b"PK\x03\x04probe")
        self.assertEqual(headers.get("Content-Type"), "application/zip")
        self._assert_banner_and_nosniff(headers)


class RestBodyCapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="vault_rest_cap_")
        cls._bundles = Path(cls._tmp.name) / "bundles"
        cls._bundles.mkdir()
        cls._patcher = mock.patch.object(
            vault_rest_api, "BUNDLES_DIR", cls._bundles
        )
        cls._patcher.start()
        cls._server = ThreadingHTTPServer(
            ("127.0.0.1", 0), vault_rest_api.VaultAPIHandler
        )
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(
            target=cls._server.serve_forever, daemon=True
        )
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        cls._patcher.stop()
        cls._tmp.cleanup()

    def test_oversize_body_is_413(self):
        # Raw socket: send headers only, then read the 413. A urllib
        # client sending the whole 1 MiB+ body races the server, which
        # rejects on Content-Length without reading the body — the
        # client then trips on a broken pipe instead of seeing the
        # 413. Headers-only is the deterministic way to observe it.
        import socket

        body_len = vault_rest_api.MAX_BODY_BYTES + 1
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            sock.sendall(
                (
                    "POST /api/v1/assets/bgm HTTP/1.1\r\n"
                    "Host: 127.0.0.1\r\n"
                    "Content-Type: application/json\r\n"
                    f"Content-Length: {body_len}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode("utf-8")
            )
            raw = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                raw += chunk
        finally:
            sock.close()
        head, _, body = raw.partition(b"\r\n\r\n")
        self.assertIn(b"413", head.split(b"\r\n")[0])
        payload = json.loads(body.decode("utf-8"))
        self.assertEqual(payload["status"], "error")


class RestOutputDirTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # No BUNDLES_DIR patch here: sandboxed output_dir resolves
        # against the real repo root, and the download-URL check needs
        # the real BUNDLES_DIR (generated_bundles/) to agree.
        cls._server = ThreadingHTTPServer(
            ("127.0.0.1", 0), vault_rest_api.VaultAPIHandler
        )
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(
            target=cls._server.serve_forever, daemon=True
        )
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        shutil.rmtree(ROOT / "generated_bundles" / "test-p32", ignore_errors=True)
        shutil.rmtree(ROOT / "vault_test_out", ignore_errors=True)

    def _post(self, path, body):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_output_dir_inside_bundles_honoured_with_url(self):
        code, payload = self._post(
            "/api/v1/assets/sfx",
            {"kind": "tap", "output_dir": "generated_bundles/test-p32"},
        )
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(
            (ROOT / "generated_bundles" / "test-p32" / "sfx_tap.wav").exists()
        )
        self.assertIn("download_url", payload)
        shutil.rmtree(ROOT / "generated_bundles" / "test-p32", ignore_errors=True)

    def test_output_dir_outside_bundles_has_no_url(self):
        code, payload = self._post(
            "/api/v1/assets/sfx",
            {"kind": "tap", "output_dir": "vault_test_out"},
        )
        self.assertEqual(code, 200, payload)
        self.assertTrue((ROOT / "vault_test_out" / "sfx_tap.wav").exists())
        self.assertNotIn("download_url", payload)

    def test_output_dir_escape_is_422(self):
        code, payload = self._post(
            "/api/v1/assets/sfx",
            {"kind": "tap", "output_dir": "../evil"},
        )
        self.assertEqual(code, 422)
        self.assertEqual(payload["status"], "error")


class ServerBindTests(unittest.TestCase):
    def test_binds_configured_host_and_port(self):
        env = dict(os.environ)
        env["VAULT_API_HOST"] = "127.0.0.1"
        # Q6: bind an ephemeral port (0) instead of fixed 18787, so
        # two concurrent runs of this test can no longer collide.
        env["VAULT_API_PORT"] = "0"
        proc = subprocess.Popen(
            # -u: unbuffered, or the "listening" line sits in the
            # child's pipe buffer and readline() blocks forever.
            [sys.executable, "-u", "studio_service/vault_rest_api.py"],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            deadline = time.time() + 15
            port = None
            line = ""
            while time.time() < deadline:
                line = proc.stdout.readline()
                match = re.search(
                    r"listening on http://127\.0\.0\.1:(\d+)", line
                )
                if match:
                    port = int(match.group(1))
                    break
            self.assertIsNotNone(port, f"no listening line seen; last line: {line!r}")
            self.assertNotEqual(port, 0, "server printed the unbound port 0")
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=5
            ) as resp:
                self.assertEqual(resp.status, 200)
        finally:
            proc.terminate()
            proc.wait(timeout=10)


class TcsRestCapTests(unittest.TestCase):
    def _fake_response(self, body: bytes):
        class FakeResp:
            headers = {"Content-Type": "audio/wav"}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, n=-1):
                return body if n < 0 else body[:n]

        return FakeResp()

    def test_over_cap_response_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.wav"
            with mock.patch.object(
                tcs_bridge, "MAX_TCS_REST_BYTES", 100
            ):
                with mock.patch.object(
                    tcs_bridge.urllib.request,
                    "urlopen",
                    return_value=self._fake_response(b"RIFF" + b"x" * 200),
                ):
                    self.assertIsNone(
                        tcs_bridge.try_tcs_rest_audio(
                            "prompt", "sfx", 1.0, out
                        )
                    )
            self.assertFalse(out.exists())

    def test_under_cap_response_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.wav"
            with mock.patch.object(
                tcs_bridge, "MAX_TCS_REST_BYTES", 100
            ):
                with mock.patch.object(
                    tcs_bridge.urllib.request,
                    "urlopen",
                    return_value=self._fake_response(b"RIFF" + b"x" * 10),
                ):
                    res = tcs_bridge.try_tcs_rest_audio(
                        "prompt", "sfx", 1.0, out
                    )
            self.assertIsNotNone(res)
            self.assertTrue(out.exists())


if __name__ == "__main__":
    unittest.main()
