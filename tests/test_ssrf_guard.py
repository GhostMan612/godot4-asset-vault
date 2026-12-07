"""SSRF guard on fetched URLs (A1).

``validate_http_url`` resolves the host and refuses private / loopback /
link-local / reserved / multicast addresses; the image-API item-URL
fetch refuses redirects instead of following them. Offline: DNS is
stubbed everywhere (``mock.patch`` on ``socket.getaddrinfo``), and the
redirect tests run against a real loopback stub server — opened directly
with the no-redirect opener, never through ``validate_http_url``.
"""

import base64
import io
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from studio_service import image_forge  # noqa: E402
from studio_service.foundry_config import FoundryConfig  # noqa: E402
from studio_service.path_sandbox import validate_http_url  # noqa: E402

# 1x1 red PNG (same bytes as tests/test_bounded_http_reads.py).
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

PUBLIC_IP = "93.184.216.34"


def _infos(*ips):
    """Fake ``socket.getaddrinfo`` answers for the given IP strings."""
    out = []
    for ip in ips:
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        out.append((family, socket.SOCK_STREAM, 6, "", (ip, 0)))
    return out


class _FakeResp:
    """Minimal HTTP-response stand-in backed by a bytes buffer."""

    def __init__(self, body: bytes):
        self._body = io.BytesIO(body)
        self.headers = {"Content-Length": str(len(body))}

    def read(self, n=-1):
        return self._body.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestValidateHttpUrlResolvedIp(unittest.TestCase):
    def test_acceptance_examples_raise(self):
        # The A1 plan's three acceptance URLs. The first two are IP
        # literals (no DNS); localhost resolves via the stubbed resolver.
        with self.assertRaises(ValueError):
            validate_http_url("http://127.0.0.1:11450/api/tags")
        with self.assertRaises(ValueError):
            validate_http_url("http://169.254.169.254/")
        with mock.patch(
            "socket.getaddrinfo", return_value=_infos("127.0.0.1", "::1")
        ):
            with self.assertRaises(ValueError):
                validate_http_url("http://localhost:8787/")

    def test_private_ip_literals_refused(self):
        for bad in (
            "http://10.0.0.1/x",
            "http://172.16.0.1/x",
            "http://172.31.255.255/x",
            "http://192.168.1.1/x",
            "http://0.0.0.0/x",
            "http://100.64.0.1/x",  # CGNAT, is_private in 3.12
            "http://169.254.1.1/x",  # link-local
            "http://224.0.0.1/x",  # multicast
            "http://240.0.0.1/x",  # reserved
            "http://[::1]/x",
            "http://[fe80::1]/x",
            "http://[fd00::1]/x",
            "http://[ff02::1]/x",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_http_url(bad)

    def test_public_ip_literals_pass(self):
        for good in (
            "https://93.184.216.34/api",
            "http://8.8.8.8/x",
            "http://1.1.1.1/x",
            "https://[2606:4700:4700::1111]/x",
        ):
            with self.subTest(good=good):
                self.assertEqual(validate_http_url(good), good)

    def test_hostname_resolving_to_private_refused(self):
        with mock.patch(
            "socket.getaddrinfo", return_value=_infos("10.1.2.3")
        ):
            with self.assertRaises(ValueError):
                validate_http_url("https://internal.example.com/x")

    def test_hostname_resolving_to_mixed_public_and_private_refused(self):
        # One private address in the answer is enough: the fetch may
        # land on it, so the whole hostname is refused.
        with mock.patch(
            "socket.getaddrinfo",
            return_value=_infos(PUBLIC_IP, "192.168.0.5"),
        ):
            with self.assertRaises(ValueError):
                validate_http_url("https://mixed.example.com/x")

    def test_hostname_resolving_to_public_passes(self):
        with mock.patch(
            "socket.getaddrinfo", return_value=_infos(PUBLIC_IP)
        ):
            url = "https://example.com/api"
            self.assertEqual(validate_http_url(url), url)

    def test_hostname_resolving_to_public_ipv6_passes(self):
        with mock.patch(
            "socket.getaddrinfo", return_value=_infos("2606:4700:4700::1111")
        ):
            url = "https://example.com/api"
            self.assertEqual(validate_http_url(url), url)

    def test_unresolvable_host_refused(self):
        with mock.patch(
            "socket.getaddrinfo",
            side_effect=socket.gaierror("Name or service not known"),
        ):
            with self.assertRaises(ValueError):
                validate_http_url("https://does-not-exist.invalid/x")


class _RedirectHandler(BaseHTTPRequestHandler):
    hits = []  # paths requested, in order

    def log_message(self, *a):
        pass

    def do_GET(self):
        _RedirectHandler.hits.append(self.path)
        if self.path == "/redirect":
            body = b"moved"
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/never")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(TINY_PNG)))
            self.end_headers()
            self.wfile.write(TINY_PNG)


class TestNoRedirectHandler(unittest.TestCase):
    def setUp(self):
        _RedirectHandler.hits = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _RedirectHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()

    def _opener(self):
        import urllib.request

        return urllib.request.build_opener(image_forge._NoRedirectHandler())

    def test_redirect_to_loopback_refused_not_followed(self):
        # The acceptance shape: a 302 to loopback is refused, not
        # followed — the stub server sees exactly one request.
        with self.assertRaises(ValueError):
            with self._opener().open(f"{self.base}/redirect", timeout=10) as resp:
                resp.read()
        self.assertEqual(_RedirectHandler.hits, ["/redirect"])

    def test_non_redirect_fetch_still_works(self):
        with self._opener().open(f"{self.base}/img.png", timeout=10) as resp:
            self.assertEqual(resp.read(), TINY_PNG)


class TestGenerateViaApiItemFetch(unittest.TestCase):
    """The item-URL fetch goes through the no-redirect opener (A1)."""

    def setUp(self):
        self._tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.out = Path(self._tmp) / "out.png"
        self.enterContext(
            mock.patch.dict(
                os.environ,
                {"IMAGE_API_URL": "https://example.com", "IMAGE_API_KEY": "test-key"},
            )
        )
        # Both the endpoint and the item URL are public hostnames; stub
        # the resolver so no live DNS happens.
        self.enterContext(
            mock.patch("socket.getaddrinfo", return_value=_infos(PUBLIC_IP))
        )

    def _fake_urlopen(self, payload):
        """Endpoint POST only: any other urlopen call is a test failure."""

        def _open(url_or_req, *args, **kwargs):
            url = url_or_req.full_url if hasattr(url_or_req, "full_url") else url_or_req
            if "/images/generations" not in str(url):
                raise AssertionError(f"unexpected urlopen call to {url!r}")
            return _FakeResp(json.dumps(payload).encode())

        return _open

    def _call_api(self):
        return image_forge._generate_via_api(
            "a red square", self.out, 64, 64, FoundryConfig()
        )

    def test_item_url_fetch_uses_no_redirect_opener(self):
        calls = {}

        class _FakeOpener:
            def open(self, url, timeout=None):
                calls["url"] = url
                calls["timeout"] = timeout
                return _FakeResp(TINY_PNG)

        opener = _FakeOpener()
        with (
            mock.patch.object(
                image_forge.urllib.request,
                "urlopen",
                side_effect=self._fake_urlopen(
                    {"data": [{"url": "https://example.com/img.png"}]}
                ),
            ),
            mock.patch.object(
                image_forge.urllib.request, "build_opener", return_value=opener
            ) as build_opener,
        ):
            res = self._call_api()
        # The opener was built with exactly one handler, the
        # no-redirect one — and the item fetch went through it, not
        # through plain urlopen (which would have raised above).
        (handler,) = build_opener.call_args.args
        self.assertIsInstance(handler, image_forge._NoRedirectHandler)
        self.assertEqual(calls["url"], "https://example.com/img.png")
        self.assertEqual(res["backend"], "api")
        self.assertEqual(self.out.read_bytes(), TINY_PNG)

    def test_private_item_url_refused_before_any_fetch(self):
        with (
            mock.patch.object(
                image_forge.urllib.request,
                "urlopen",
                side_effect=self._fake_urlopen(
                    {"data": [{"url": "http://127.0.0.1:11450/secret"}]}
                ),
            ),
            mock.patch.object(
                image_forge.urllib.request, "build_opener"
            ) as build_opener,
        ):
            with self.assertRaises(ValueError):
                self._call_api()
        build_opener.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_loopback_endpoint_refused(self):
        # A1 applies at both call sites, so a loopback IMAGE_API_URL is
        # refused too — recorded behavior change, not an accident.
        with mock.patch.dict(os.environ, {"IMAGE_API_URL": "http://127.0.0.1:9999"}):
            with mock.patch.object(
                image_forge.urllib.request,
                "urlopen",
                side_effect=AssertionError("must not fetch"),
            ):
                with self.assertRaises(ValueError):
                    self._call_api()
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
