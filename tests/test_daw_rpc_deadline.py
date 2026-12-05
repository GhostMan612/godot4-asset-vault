"""Tests for P33 (M22): the DAW RPC deadline is wall-clock.

A fake DAW is a real socketpair with a server thread, so the tests
exercise the actual socket code:

- A response arriving in many small chunks is read whole (the old
  chunk-count deadline truncated it after ``timeout`` chunks).
- A trickling peer is abandoned after ~``timeout`` seconds, not
  ~timeout².
- A silent peer is abandoned after ~``timeout`` seconds.
- A fast peer still returns its result.
"""

import json
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service import tcs_audio_bridge as bridge


def _serve(sock, chunks, delay=0.0, hold=0.0):
    """Server thread: read the request line first (like a real DAW),
    then send each chunk with `delay` between them, then optionally
    hold the socket open silently for `hold` seconds (black hole)."""
    try:
        request = b""
        while b"\n" not in request:
            data = sock.recv(4096)
            if not data:
                return
            request += data
        for chunk in chunks:
            if delay:
                time.sleep(delay)
            sock.sendall(chunk)
        if hold:
            time.sleep(hold)
    except OSError:
        pass
    finally:
        try:
            sock.close()
        except OSError:
            pass


class DawRpcDeadlineTests(unittest.TestCase):
    def _rpc_with_server(self, chunks, delay, timeout, hold=0.0):
        client, server = socket.socketpair()
        thread = threading.Thread(
            target=_serve, args=(server, chunks, delay, hold), daemon=True
        )
        thread.start()
        try:
            with mock.patch.object(
                bridge.socket, "create_connection", return_value=client
            ):
                start = time.monotonic()
                result = bridge._daw_rpc("daw.get_state", {}, timeout=timeout)
                elapsed = time.monotonic() - start
            return result, elapsed
        finally:
            try:
                client.close()
            except OSError:
                pass
            thread.join(timeout=5)

    def test_many_small_chunks_read_whole(self):
        # 20 chunks of ~10 bytes over ~1s, timeout 5: the old code
        # truncated after 5 chunks and failed to parse.
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "result": {"state": "ready"}}
        ).encode("utf-8") + b"\n"
        chunks = [payload[i : i + 5] for i in range(0, len(payload), 5)]
        self.assertGreater(len(chunks), 10)
        result, elapsed = self._rpc_with_server(chunks, 0.05, timeout=5)
        self.assertEqual(result, {"state": "ready"})
        self.assertLess(elapsed, 4.0)

    def test_trickling_peer_abandoned_after_timeout(self):
        # 1 byte every 1.9s, timeout 2: the old code took ~3.8s (two
        # chunks x ~1.9s); wall-clock deadline abandons at ~2s.
        result, elapsed = self._rpc_with_server([b"{", b'"'], 1.9, timeout=2)
        self.assertIsNone(result)
        self.assertLess(elapsed, 3.0)

    def test_silent_peer_abandoned_after_timeout(self):
        # Peer reads the request, then holds the socket open in
        # silence: abandoned after ~timeout, not forever.
        result, elapsed = self._rpc_with_server([], 0.0, timeout=2, hold=10.0)
        self.assertIsNone(result)
        self.assertLess(elapsed, 4.0)
        self.assertGreaterEqual(elapsed, 1.5)

    def test_fast_peer_returns_result(self):
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}
        ).encode("utf-8") + b"\n"
        result, elapsed = self._rpc_with_server([payload], 0.0, timeout=5)
        self.assertEqual(result, {"ok": True})
        self.assertLess(elapsed, 2.0)

    def test_error_response_returns_none(self):
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "error": {"code": -1, "message": "x"}}
        ).encode("utf-8") + b"\n"
        result, _ = self._rpc_with_server([payload], 0.0, timeout=5)
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
