"""Tests for R12 (M7): forge_status runs its 7 peer probes concurrently
with an overall ~4 s deadline.

Fixture: black-hole listeners on all four peer ports (Ollama, TCS API,
ComfyUI, DAW IPC) — a listener that accepts and never answers, the
same fixture the audit used (17.17 s sequential). Against it the
sequential version took ~17-19 s; the parallel version must return
in <5 s (worst case is the slowest per-probe timeout, 3 s). The
refused-peers case must stay <0.5 s, and the response shape must be
identical between the two cases.
"""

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

from studio_service import forge_pipeline
from studio_service.forge_pipeline import (
    FORGE_STATUS_PROBE_DEADLINE_S,
    forge_status,
)
from studio_service.foundry_config import FoundryConfig


class BlackHole:
    """TCP listeners that accept and never answer (M7 audit fixture).

    One listener per peer port; each accept loop keeps accepting so
    every probe gets a connected socket that never replies.
    """

    def __init__(self, count=4):
        self._sockets = []
        self._accepted = []
        self._stop = threading.Event()
        self.ports = []
        for _ in range(count):
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", 0))
            srv.listen(16)
            srv.settimeout(0.2)
            self._sockets.append(srv)
            self.ports.append(srv.getsockname()[1])
            threading.Thread(target=self._accept_loop, args=(srv,), daemon=True).start()

    def _accept_loop(self, srv):
        while not self._stop.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self._accepted.append(conn)  # hold open: never recv/send/close

    def close(self):
        self._stop.set()
        for conn in self._accepted:
            try:
                conn.close()
            except OSError:
                pass
        for srv in self._sockets:
            try:
                srv.close()
            except OSError:
                pass


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _blackhole_cfg(hole):
    ollama_p, tcs_p, comfy_p, daw_p = hole.ports
    return FoundryConfig(
        ollama_url=f"http://127.0.0.1:{ollama_p}",
        tcs_api_url=f"http://127.0.0.1:{tcs_p}",
        comfyui_url=f"http://127.0.0.1:{comfy_p}",
        tcs_daw_host="127.0.0.1",
        tcs_daw_port=daw_p,
    )


def _refused_cfg():
    return FoundryConfig(
        ollama_url=f"http://127.0.0.1:{_free_port()}",
        tcs_api_url=f"http://127.0.0.1:{_free_port()}",
        comfyui_url=f"http://127.0.0.1:{_free_port()}",
        tcs_daw_host="127.0.0.1",
        tcs_daw_port=_free_port(),
    )


def _assert_all_peers_offline(testcase, status):
    testcase.assertEqual(status["status"], "ok")
    for key, value in status["services"].items():
        testcase.assertIs(value, False, key)
    for key, value in status["tcs"].items():
        testcase.assertIs(value, False, key)
    testcase.assertIs(status["image_backends"]["comfyui"], False)
    testcase.assertEqual(status["image_backend_selected"], "procedural")


class ForgeStatusParallelTests(unittest.TestCase):
    def test_blackhole_fixture_returns_under_5s(self):
        hole = BlackHole(4)
        try:
            cfg = _blackhole_cfg(hole)
            with mock.patch.dict(
                os.environ,
                {"TCS_MCP_URL": f"http://127.0.0.1:{hole.ports[1]}/mcp"},
            ):
                start = time.monotonic()
                status = forge_status(cfg)
                elapsed = time.monotonic() - start
            self.assertLess(elapsed, 5.0, f"black-hole forge_status took {elapsed:.2f}s")
            _assert_all_peers_offline(self, status)
        finally:
            hole.close()

    def test_refused_peers_under_half_second_and_same_shape(self):
        hole = BlackHole(4)
        try:
            with mock.patch.dict(
                os.environ,
                {"TCS_MCP_URL": f"http://127.0.0.1:{hole.ports[1]}/mcp"},
            ):
                start = time.monotonic()
                blackhole = forge_status(_blackhole_cfg(hole))
                blackhole_s = time.monotonic() - start
            self.assertLess(blackhole_s, 5.0)
            start = time.monotonic()
            refused = forge_status(_refused_cfg())
            refused_s = time.monotonic() - start
            self.assertLess(refused_s, 0.5, f"refused-peers forge_status took {refused_s:.3f}s")
            # Same shape: identical key sets at every level, identical
            # non-probe content, all probe booleans False in both.
            self.assertEqual(set(blackhole), set(refused))
            for section in ("services", "tcs", "image_backends", "config", "paths"):
                self.assertEqual(set(blackhole[section]), set(refused[section]), section)
            # Configs agree except tcs_daw_port, which must differ: the
            # black-hole case points at the live listener, the refused
            # case at a closed port (the port itself is not disclosed
            # as a URL, only the number).
            bh_config = dict(blackhole["config"])
            rf_config = dict(refused["config"])
            bh_config.pop("tcs_daw_port")
            rf_config.pop("tcs_daw_port")
            self.assertEqual(bh_config, rf_config)
            self.assertEqual(blackhole["paths"], refused["paths"])
            self.assertEqual(blackhole["warnings"], refused["warnings"])
            self.assertEqual(blackhole["audio_sources"], refused["audio_sources"])
            _assert_all_peers_offline(self, blackhole)
            _assert_all_peers_offline(self, refused)
        finally:
            hole.close()

    def test_response_shape_keys(self):
        status = forge_status(_refused_cfg())
        self.assertEqual(
            set(status),
            {
                "status",
                "config",
                "paths",
                "warnings",
                "services",
                "tcs",
                "image_backends",
                "image_backend_selected",
                "audio_sources",
            },
        )
        self.assertEqual(
            set(status["services"]),
            {"ollama_11450_online", "tcs_api_online", "comfyui_online"},
        )
        self.assertEqual(
            set(status["tcs"]),
            {"daw_ipc_online", "rest_online", "mcp_online"},
        )
        self.assertEqual(
            set(status["image_backends"]),
            {"comfyui", "api", "diffusers", "procedural"},
        )

    def test_overall_deadline_caps_a_hung_probe(self):
        # A probe that ignores its per-probe timeout must not hold
        # forge_status past the overall deadline (~4 s).
        def _hung(url, timeout=2.0):
            time.sleep(30)
            return True

        with mock.patch.object(forge_pipeline, "_probe_http", _hung):
            start = time.monotonic()
            status = forge_status(_refused_cfg())
            elapsed = time.monotonic() - start
        self.assertGreaterEqual(elapsed, FORGE_STATUS_PROBE_DEADLINE_S - 1.0)
        self.assertLess(elapsed, 5.0, f"hung probe held forge_status for {elapsed:.2f}s")
        _assert_all_peers_offline(self, status)

    def test_deadline_constant_is_about_4s(self):
        self.assertEqual(FORGE_STATUS_PROBE_DEADLINE_S, 4.0)


class RestForgeStatusBlackholeTests(unittest.TestCase):
    """REST /api/v1/forge/status under the black-hole fixture: p95 <5 s."""

    def test_status_endpoint_under_blackhole_fixture(self):
        hole = BlackHole(4)
        ollama_p, tcs_p, comfy_p, daw_p = hole.ports
        env = dict(os.environ)
        env.update(
            {
                "LOCAL_LLM_URL": f"http://127.0.0.1:{ollama_p}",
                "TCS_API_URL": f"http://127.0.0.1:{tcs_p}",
                "TCS_MCP_URL": f"http://127.0.0.1:{tcs_p}/mcp",
                "COMFYUI_URL": f"http://127.0.0.1:{comfy_p}",
                "TCS_DAW_HOST": "127.0.0.1",
                "TCS_DAW_PORT": str(daw_p),
                "VAULT_API_HOST": "127.0.0.1",
                "VAULT_API_PORT": "18788",
            }
        )
        proc = subprocess.Popen(
            [sys.executable, "-u", "studio_service/vault_rest_api.py"],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            deadline = time.time() + 15
            line = ""
            while time.time() < deadline:
                line = proc.stdout.readline()
                if "listening on http://127.0.0.1:18788" in line:
                    break
            self.assertIn("18788", line)
            durations = []
            for _ in range(3):
                start = time.monotonic()
                with urllib.request.urlopen(
                    "http://127.0.0.1:18788/api/v1/forge/status", timeout=10
                ) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode("utf-8"))
                durations.append(time.monotonic() - start)
                self.assertEqual(payload["status"], "ok")
                _assert_all_peers_offline(self, payload)
            durations.sort()
            p95 = durations[-1]  # p95 of 3 samples is the max
            self.assertLess(p95, 5.0, f"REST forge/status p95 {p95:.2f}s under black-hole fixture")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            if proc.stdout is not None:
                proc.stdout.close()
            hole.close()


if __name__ == "__main__":
    unittest.main()
