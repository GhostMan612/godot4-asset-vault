"""Bounded outbound HTTP reads (R22/m17).

``resp.read(MAX)`` with a ``Content-Length`` pre-check in ``fetch_bytes``
(CC0 sync), the ``image_forge`` API fetch, and ``http_json``. Over-cap
responses are refused with ``ResponseTooLargeError`` — never silently
truncated and never read unbounded. Caps: 64 MiB for image payloads,
10 MiB for JSON.
"""

import base64
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import sync_cc0_pbr_api  # noqa: E402
from studio_service import image_forge  # noqa: E402
from studio_service.foundry_config import FoundryConfig  # noqa: E402
from studio_service.image_utils import (  # noqa: E402
    MAX_IMAGE_RESPONSE_BYTES,
    MAX_JSON_RESPONSE_BYTES,
    ResponseTooLargeError,
    http_json,
    read_bounded,
)

# 1x1 red PNG (valid image bytes for the API-fetch normal-flow tests).
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class _FakeResp:
    """Minimal HTTP-response stand-in backed by a bytes buffer."""

    def __init__(self, body: bytes, content_length=None):
        self._body = io.BytesIO(body)
        self.headers = {}
        if content_length is not None:
            self.headers["Content-Length"] = str(content_length)

    def read(self, n=-1):
        return self._body.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _InfiniteResp:
    """A response that never ends: every read(n) returns n fresh bytes.

    If ``read_bounded`` ever called ``read()`` without a size, this would
    allocate without bound — so it records every requested size.
    """

    def __init__(self):
        self.headers = {}
        self.read_sizes = []

    def read(self, n=-1):
        self.read_sizes.append(n)
        return b"x" * n if n > 0 else b"x" * (1024 * 1024)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@contextmanager
def _patched_urlopen(module, resp):
    """Patch ``module``'s ``urllib.request.urlopen`` to return ``resp``."""
    with mock.patch.object(module.urllib.request, "urlopen", return_value=resp):
        yield


class TestReadBounded(unittest.TestCase):
    def test_caps_are_the_plan_values(self):
        self.assertEqual(MAX_JSON_RESPONSE_BYTES, 10 * 1024 * 1024)
        self.assertEqual(MAX_IMAGE_RESPONSE_BYTES, 64 * 1024 * 1024)

    def test_body_under_cap_is_returned_whole(self):
        self.assertEqual(read_bounded(_FakeResp(b"abc", 3), 64), b"abc")

    def test_body_exactly_at_cap_is_returned(self):
        self.assertEqual(read_bounded(_FakeResp(b"a" * 64, 64), 64), b"a" * 64)

    def test_large_content_length_refused_before_any_read(self):
        class _MustNotRead(_FakeResp):
            def read(self, n=-1):
                raise AssertionError("read_bounded read the body despite the pre-check")

        with self.assertRaises(ResponseTooLargeError):
            read_bounded(_MustNotRead(b"tiny", 10 ** 9), 64)

    def test_oversized_body_without_content_length_is_refused(self):
        # No Content-Length at all: the bounded read must still stop.
        with self.assertRaises(ResponseTooLargeError):
            read_bounded(_FakeResp(b"a" * 65), 64)

    def test_malformed_content_length_falls_through_to_bounded_read(self):
        resp = _FakeResp(b"ok", content_length=None)
        resp.headers["Content-Length"] = "not-a-number"
        self.assertEqual(read_bounded(resp, 64), b"ok")

    def test_never_reads_unbounded_from_an_endless_stream(self):
        resp = _InfiniteResp()
        with self.assertRaises(ResponseTooLargeError):
            read_bounded(resp, 64)
        # Exactly one read, sized cap + 1 — never an unbounded read().
        self.assertEqual(resp.read_sizes, [65])


class _StubHandler(BaseHTTPRequestHandler):
    routes = {}  # path -> (body: bytes, content_length: int | None)

    def log_message(self, *a):
        pass

    def _serve(self):
        body, content_length = self.routes[self.path]
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        if content_length is not None:
            self.send_header("Content-Length", str(content_length))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # client refused early (pre-check) and closed; fine

    def do_GET(self):
        self._serve()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self._serve()


class _StubServerMixin(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()

    def _route(self, path, body, content_length="auto"):
        if content_length == "auto":
            content_length = len(body)
        _StubHandler.routes[path] = (body, content_length)


class TestHttpJsonBounded(_StubServerMixin):
    def test_normal_get_and_post_unaffected(self):
        body = json.dumps({"ok": True}).encode()
        self._route("/ping", body)
        self.assertEqual(http_json(f"{self.base}/ping"), {"ok": True})
        self.assertEqual(http_json(f"{self.base}/ping", {"a": 1}), {"ok": True})

    def test_honest_oversized_content_length_refused(self):
        body = json.dumps({"x": "a" * 256}).encode()
        self._route("/big", body)  # honest Content-Length > cap
        with self.assertRaises(ResponseTooLargeError):
            http_json(f"{self.base}/big", max_bytes=64)

    def test_lying_oversized_content_length_refused_without_reading_body(self):
        # Declares 1 MiB but only ever sends a few bytes: the pre-check
        # must refuse before the client waits on / reads the body.
        self._route("/lying", b'{"ok": true}', content_length=1024 * 1024)
        with self.assertRaises(ResponseTooLargeError):
            http_json(f"{self.base}/lying", max_bytes=64)

    def test_oversized_body_without_content_length_refused(self):
        body = json.dumps({"x": "a" * 4096}).encode()
        self._route("/streaming", body, content_length=None)
        with self.assertRaises(ResponseTooLargeError):
            http_json(f"{self.base}/streaming", max_bytes=64)


class TestFetchBytesBounded(unittest.TestCase):
    # fetch_bytes enforces HTTPS, so the transport is a mocked urlopen
    # returning a fake response; the stub-server tests above cover the
    # same read_bounded path over a real socket via http_json.

    def test_normal_fetch_bytes_and_fetch_json_unaffected(self):
        payload = json.dumps({"assets": ["stone"]}).encode()
        with _patched_urlopen(sync_cc0_pbr_api, _FakeResp(payload, len(payload))):
            self.assertEqual(
                sync_cc0_pbr_api.fetch_bytes("https://example.invalid/x", max_bytes=64),
                payload,
            )
        with _patched_urlopen(sync_cc0_pbr_api, _FakeResp(payload, len(payload))):
            self.assertEqual(
                sync_cc0_pbr_api.fetch_json("https://example.invalid/x"),
                {"assets": ["stone"]},
            )

    def test_fetch_bytes_refuses_oversized_body(self):
        big = b"a" * (1024 * 1024)
        with _patched_urlopen(sync_cc0_pbr_api, _FakeResp(big, len(big))):
            with self.assertRaises(ResponseTooLargeError):
                sync_cc0_pbr_api.fetch_bytes("https://example.invalid/x", max_bytes=64)

    def test_fetch_bytes_read_is_bounded_even_without_content_length(self):
        resp = _InfiniteResp()
        with _patched_urlopen(sync_cc0_pbr_api, resp):
            with self.assertRaises(ResponseTooLargeError):
                sync_cc0_pbr_api.fetch_bytes("https://example.invalid/x", max_bytes=64)
        self.assertEqual(resp.read_sizes, [65])

    def test_fetch_json_uses_the_json_cap_by_default(self):
        # A body over 10 MiB would be fine for the 64 MiB image cap but
        # must be refused by fetch_json's 10 MiB cap.
        body = b'{"x": "' + b"a" * (10 * 1024 * 1024) + b'"}'
        with _patched_urlopen(sync_cc0_pbr_api, _FakeResp(body, len(body))):
            with self.assertRaises(ResponseTooLargeError):
                sync_cc0_pbr_api.fetch_json("https://example.invalid/x")

    def test_non_https_still_blocked(self):
        with self.assertRaises(ValueError):
            sync_cc0_pbr_api.fetch_bytes("http://example.invalid/x")


class TestImageForgeApiFetchBounded(_StubServerMixin):
    def setUp(self):
        super().setUp()
        self._tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.out = Path(self._tmp) / "out.png"
        env = {
            "IMAGE_API_URL": self.base,
            "IMAGE_API_KEY": "test-key",
        }
        self.enterContext(mock.patch.dict(os.environ, env))
        # A1: validate_http_url now refuses loopback, and this stub server
        # IS loopback by design — so these bounded-read tests bypass the
        # validator (they test R22's read caps, not URL validation; SSRF
        # behavior is covered by tests/test_ssrf_guard.py).
        self.enterContext(
            mock.patch.object(image_forge, "validate_http_url", side_effect=lambda u: u)
        )

    def _call_api(self):
        return image_forge._generate_via_api(
            "a red square", self.out, 64, 64, FoundryConfig()
        )

    def test_b64_json_normal_flow_unaffected(self):
        body = json.dumps(
            {"data": [{"b64_json": base64.b64encode(TINY_PNG).decode()}]}
        ).encode()
        self._route("/images/generations", body)
        res = self._call_api()
        self.assertEqual(res["backend"], "api")
        self.assertEqual(self.out.read_bytes(), TINY_PNG)

    def test_url_normal_flow_unaffected(self):
        body = json.dumps({"data": [{"url": f"{self.base}/img.png"}]}).encode()
        self._route("/images/generations", body)
        self._route("/img.png", TINY_PNG)
        res = self._call_api()
        self.assertEqual(res["backend"], "api")
        self.assertEqual(self.out.read_bytes(), TINY_PNG)

    def test_oversized_generations_response_refused(self):
        # Generations responses carry base64 image data; with the cap
        # patched small, a ~1 KB JSON body must be refused and no file
        # written.
        body = json.dumps(
            {"data": [{"b64_json": base64.b64encode(b"a" * 512).decode()}]}
        ).encode()
        self.assertGreater(len(body), 64)
        self._route("/images/generations", body)
        with mock.patch.object(image_forge, "MAX_IMAGE_RESPONSE_BYTES", 64):
            with self.assertRaises(ResponseTooLargeError):
                self._call_api()
        self.assertFalse(self.out.exists())

    def test_oversized_url_image_refused(self):
        body = json.dumps({"data": [{"url": f"{self.base}/img.png"}]}).encode()
        self._route("/images/generations", body)
        self._route("/img.png", b"\x89PNG" + b"a" * 1024)
        with mock.patch.object(image_forge, "MAX_IMAGE_RESPONSE_BYTES", 64):
            with self.assertRaises(ResponseTooLargeError):
                self._call_api()
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
