"""Tests for R13 (M6): MCP stdio server dispatches tools/call to a
bounded worker pool so a slow call cannot block ping.

The audit's M6 repro (Track 2): black-holed Ollama
(``LOCAL_LLM_URL`` -> accept-never-reply listener), ``generate_cue_sheet``
(use_llm) then ``ping`` back-to-back — both replies arrived at
t=180.48 s. After R13 the ping must be answered in <1 s while the
slow call is still running, and the slow call must still complete
with the correct result.

Timing substitution (stated, not hidden): the production Ollama
timeout is 180 s and no test waits that long. The black-hole test
below runs the REAL ``generate_cue_sheet``/``_ollama_generate`` code
path against a REAL black-hole listener, with only the urlopen
timeout capped at 5 s (180 s -> 5 s) via a monkeypatched
``urllib.request.urlopen``; the slow call therefore blocks ~5 s and
then completes with the real local-fallback cue sheet. The fake-call
tests block ~2-5 s for the same reason. The mechanism proved is
identical: the reader thread stays responsive while a worker is
blocked inside a tools/call.

Track 8 amendment (Pack 6 race test): ``test_barrier_race`` forces
simultaneous entry into two workers with a ``threading.Barrier``
(the decoder's asyncio.Barrier row ports here as threading.Barrier
— there is no asyncio in the repo) and interleaves a ping.

Unittest, not pytest: the suite is stdlib unittest and the
test-runner decision (D12) belongs to Glenn.
"""

import importlib.util
import json
import os
import queue
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "tools" / "audio_studio_mcp_server.py"

sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    # The server module does `from audio_studio_tools import ...`,
    # so tools/ must be importable when it is loaded in-process.
    sys.path.insert(0, str(ROOT / "tools"))


def _load_server():
    spec = importlib.util.spec_from_file_location(
        "audio_studio_mcp_server", SERVER
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _StdioSession:
    """Drive ``_serve_stdio`` in-process over real pipes.

    The server runs on its own thread; a reader thread queues
    ``(arrival_monotonic, response)`` per stdout line so tests can
    measure WHEN each response arrived, not just that it arrived.
    """

    def __init__(self, server):
        self._server = server
        self._r_in, self._w_in = os.pipe()
        self._r_out, self._w_out = os.pipe()
        self._in_stream = os.fdopen(self._r_in, "r", buffering=1)
        self._out_stream = os.fdopen(self._w_out, "w", buffering=1)
        self._writer = os.fdopen(self._w_in, "w", buffering=1)
        self._reader = os.fdopen(self._r_out, "r", buffering=1)
        self.responses = queue.Queue()
        self.received = []  # (arrival, response) in arrival order
        self.parse_errors = []
        self._reader_thread = threading.Thread(
            target=self._read_loop, daemon=True
        )
        self._reader_thread.start()
        self._server_thread = threading.Thread(
            target=self._server._serve_stdio,
            args=(self._in_stream, self._out_stream),
            daemon=True,
        )
        self._server_thread.start()

    def _read_loop(self):
        try:
            for line in self._reader:
                try:
                    self.responses.put((time.monotonic(), json.loads(line)))
                except ValueError as exc:
                    self.parse_errors.append((line, exc))
        except ValueError:
            pass

    def send(self, message):
        self._writer.write(json.dumps(message) + "\n")
        self._writer.flush()

    def wait_for_id(self, request_id, timeout):
        """Block until the response with ``request_id`` arrives.

        Returns ``(arrival_monotonic, response)``; every response
        seen on the way is recorded in ``self.received`` in arrival
        order, so tests can assert out-of-order delivery. Responses
        are keyed by id and may arrive out of order (R13), so a
        response consumed while waiting for an earlier id must
        still be findable here — check ``self.received`` first.
        """
        for arrived, resp in self.received:
            if resp.get("id") == request_id:
                return arrived, resp
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(
                    f"no response with id {request_id!r} within {timeout}s; "
                    f"received so far: {[r.get('id') for _, r in self.received]}"
                )
            try:
                arrived, resp = self.responses.get(timeout=remaining)
            except queue.Empty:
                raise AssertionError(
                    f"no response with id {request_id!r} within {timeout}s; "
                    f"received so far: {[r.get('id') for _, r in self.received]}"
                )
            self.received.append((arrived, resp))
            if resp.get("id") == request_id:
                return arrived, resp

    def close_stdin(self):
        try:
            self._writer.close()
        except OSError:
            pass

    def join_server(self, timeout=30):
        self._server_thread.join(timeout=timeout)
        return not self._server_thread.is_alive()

    def close(self):
        self.close_stdin()
        self.join_server(timeout=30)
        for stream in (self._in_stream, self._out_stream, self._reader):
            try:
                stream.close()
            except OSError:
                pass


def _call_payload(response):
    result = response.get("result") or {}
    content = result.get("content") or []
    assert len(content) == 1, f"expected one content block: {response!r}"
    return json.loads(content[0].get("text", ""))


class _BlackHole:
    """One TCP listener that accepts and never answers (M6 fixture)."""

    def __init__(self):
        self._stop = threading.Event()
        self._accepted = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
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
        try:
            self.sock.close()
        except OSError:
            pass


class McpStdioWorkerTests(unittest.TestCase):
    def setUp(self):
        self.server = _load_server()
        self.session = _StdioSession(self.server)
        self.addCleanup(self.session.close)
        self._tmpdirs = []
        self.addCleanup(self._cleanup_tmpdirs)

    def _cleanup_tmpdirs(self):
        for path in self._tmpdirs:
            shutil.rmtree(path, ignore_errors=True)

    def _assert_no_parse_errors(self):
        self.assertEqual(
            self.session.parse_errors,
            [],
            f"stdout lines failed to parse as JSON: {self.session.parse_errors!r}",
        )

    def test_ping_answered_while_slow_call_blocked(self):
        # M6 acceptance, core shape: a tools/call that blocks ~5 s
        # must not delay the ping that follows it. The ping is
        # answered inline on the reader thread, so it arrives in
        # <1 s — and OUT OF ORDER, before the slow call's reply
        # (id 2 before id 1), which JSON-RPC permits.
        entered = threading.Event()
        finished = threading.Event()

        def slow_call(name, arguments):
            entered.set()
            finished.wait(timeout=30)
            return {"status": "ok", "marker": arguments.get("marker")}

        with mock.patch.object(self.server, "call_tool", slow_call):
            self.session.send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "generate_cue_sheet", "arguments": {"marker": "slow-1"}},
                }
            )
            self.assertTrue(entered.wait(timeout=10), "worker never entered the slow call")
            ping_sent = time.monotonic()
            self.session.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
            ping_arrived, ping_resp = self.session.wait_for_id(2, timeout=10)
            self.assertEqual(ping_resp.get("result"), {})
            self.assertLess(
                ping_arrived - ping_sent,
                1.0,
                f"ping took {ping_arrived - ping_sent:.2f}s while the slow call was blocked",
            )
            # The slow call is still running when ping is answered.
            self.assertFalse(finished.is_set())
            finished.set()
            _, slow_resp = self.session.wait_for_id(1, timeout=10)
            self.assertIs(slow_resp.get("result", {}).get("isError"), False)
            self.assertEqual(_call_payload(slow_resp).get("marker"), "slow-1")
        # Arrival order proves out-of-order delivery: ping (id 2)
        # arrived before the slow call (id 1).
        self.assertEqual(
            [resp.get("id") for _, resp in self.session.received],
            [2, 1],
        )
        self._assert_no_parse_errors()

    def test_blackhole_ollama_ping_while_cue_sheet_blocks(self):
        # The audit's M6 repro, with the stated timing substitution:
        # real generate_cue_sheet (use_llm) against a real black-hole
        # Ollama listener, real _ollama_generate code path — only the
        # urlopen timeout is capped 180 s -> 5 s. Ping must answer
        # in <1 s; the slow call must still complete (~5 s) with the
        # correct result: the local-fallback cue sheet (llm_used
        # False, one cue per .wav in tacplanshooter/audio/sfx).
        import audio_studio_tools

        hole = _BlackHole()
        self.addCleanup(hole.close)
        out_dir = Path(
            tempfile.mkdtemp(prefix="r13-blackhole-", dir=str(ROOT / "generated_bundles"))
        )
        self._tmpdirs.append(str(out_dir))
        rel_out = str(out_dir.relative_to(ROOT))

        real_urlopen = urllib.request.urlopen

        def capped_urlopen(url, *args, **kwargs):
            timeout = kwargs.get("timeout")
            if timeout is not None and timeout > 5:
                kwargs["timeout"] = 5
            return real_urlopen(url, *args, **kwargs)

        with (
            mock.patch.object(
                audio_studio_tools, "OLLAMA_HOST", f"http://127.0.0.1:{hole.port}"
            ),
            mock.patch.object(urllib.request, "urlopen", capped_urlopen),
        ):
            call_sent = time.monotonic()
            self.session.send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "generate_cue_sheet",
                        "arguments": {
                            "brief": "tactical breach cues",
                            "use_llm": True,
                            "output_dir": rel_out,
                        },
                    },
                }
            )
            # Let the worker enter the blocked urlopen before pinging.
            time.sleep(0.5)
            ping_sent = time.monotonic()
            self.session.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
            ping_arrived, ping_resp = self.session.wait_for_id(2, timeout=10)
            self.assertEqual(ping_resp.get("result"), {})
            self.assertLess(
                ping_arrived - ping_sent,
                1.0,
                f"ping took {ping_arrived - ping_sent:.2f}s while generate_cue_sheet was blocked on black-holed Ollama",
            )
            _, slow_resp = self.session.wait_for_id(1, timeout=30)
            slow_elapsed = time.monotonic() - call_sent
            self.assertLess(slow_elapsed, 30.0, f"slow call took {slow_elapsed:.2f}s")
            self.assertGreaterEqual(
                slow_elapsed, 4.0, f"slow call returned in {slow_elapsed:.2f}s — the black hole did not block it"
            )
            self.assertIs(slow_resp.get("result", {}).get("isError"), False)
            payload = _call_payload(slow_resp)
            self.assertEqual(payload.get("status"), "ok")
            self.assertIs(payload.get("llm_used"), False)
            cues = payload.get("cue_sheet", {}).get("cues", [])
            self.assertEqual(len(cues), 8, f"expected one cue per .wav in tacplanshooter/audio/sfx, got {cues!r}")
            self.assertTrue(
                (out_dir / "cue_sheet.json").is_file(),
                "fallback cue sheet was not written",
            )
        self._assert_no_parse_errors()

    def test_barrier_race_concurrent_calls_and_ping(self):
        # Track 8 amendment: force simultaneous entry into two
        # workers with a threading.Barrier and interleave a ping.
        # Both slow calls must run concurrently (second starts
        # before the first finishes), the ping must answer in <1 s
        # while both are still blocked, and both calls must complete
        # with their own correct results on clean, uncorrupted
        # stdout lines.
        barrier = threading.Barrier(2)
        spans = []
        spans_lock = threading.Lock()

        def blocking_call(name, arguments):
            started = time.monotonic()
            barrier.wait(timeout=10)
            time.sleep(2)
            with spans_lock:
                spans.append((arguments.get("marker"), started, time.monotonic()))
            return {"status": "ok", "marker": arguments.get("marker")}

        with mock.patch.object(self.server, "call_tool", blocking_call):
            self.session.send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "synthesize_sfx", "arguments": {"marker": "a"}},
                }
            )
            self.session.send(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "synthesize_sfx", "arguments": {"marker": "b"}},
                }
            )
            # Both workers are inside the barrier-gated block now;
            # ping must still answer promptly.
            ping_sent = time.monotonic()
            self.session.send({"jsonrpc": "2.0", "id": 3, "method": "ping"})
            ping_arrived, ping_resp = self.session.wait_for_id(3, timeout=10)
            self.assertEqual(ping_resp.get("result"), {})
            self.assertLess(
                ping_arrived - ping_sent,
                1.0,
                f"ping took {ping_arrived - ping_sent:.2f}s with two workers blocked",
            )
            _, resp_a = self.session.wait_for_id(1, timeout=10)
            _, resp_b = self.session.wait_for_id(2, timeout=10)
            self.assertEqual(_call_payload(resp_a).get("marker"), "a")
            self.assertEqual(_call_payload(resp_b).get("marker"), "b")
        # Simultaneous entry: the second call started before the
        # first finished (they overlapped, not serialized).
        self.assertEqual(len(spans), 2)
        spans.sort(key=lambda span: span[1])
        self.assertLess(
            spans[1][1],
            spans[0][2],
            "the two slow calls did not overlap — they ran serially",
        )
        self.assertEqual(
            {resp.get("id") for _, resp in self.session.received},
            {1, 2, 3},
        )
        self._assert_no_parse_errors()

    def test_worker_pool_is_bounded_at_four(self):
        # MCP_WORKER_THREADS = 4: six concurrent 1 s calls must
        # never have more than 4 in flight at once, and all six
        # must still complete with correct results.
        in_flight = 0
        max_in_flight = 0
        lock = threading.Lock()

        def counting_call(name, arguments):
            nonlocal in_flight, max_in_flight
            with lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
            try:
                time.sleep(1)
            finally:
                with lock:
                    in_flight -= 1
            return {"status": "ok", "marker": arguments.get("marker")}

        with mock.patch.object(self.server, "call_tool", counting_call):
            for i in range(6):
                self.session.send(
                    {
                        "jsonrpc": "2.0",
                        "id": 10 + i,
                        "method": "tools/call",
                        "params": {"name": "synthesize_sfx", "arguments": {"marker": i}},
                    }
                )
            for i in range(6):
                _, resp = self.session.wait_for_id(10 + i, timeout=15)
                self.assertEqual(_call_payload(resp).get("marker"), i)
        self.assertLessEqual(max_in_flight, 4, f"pool ran {max_in_flight} calls at once")
        self.assertEqual(max_in_flight, 4, "pool never reached 4 concurrent workers")
        self._assert_no_parse_errors()

    def test_slow_call_completes_after_stdin_eof(self):
        # EOF must drain the pool, not cut a slow call off: the
        # response is written before _serve_stdio returns.
        finished = threading.Event()

        def slow_call(name, arguments):
            finished.wait(timeout=30)
            return {"status": "ok", "marker": "drained"}

        with mock.patch.object(self.server, "call_tool", slow_call):
            self.session.send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "generate_cue_sheet", "arguments": {"marker": "drained"}},
                }
            )
            time.sleep(0.3)  # let the worker pick the call up
            finished.set()
            self.session.close_stdin()
            self.assertTrue(
                self.session.join_server(timeout=30),
                "server thread did not exit after stdin EOF",
            )
            _, resp = self.session.wait_for_id(1, timeout=10)
            self.assertEqual(_call_payload(resp).get("marker"), "drained")
        self._assert_no_parse_errors()

    def test_inline_methods_still_answered_in_order(self):
        # initialize/ping/tools/list stay on the reader thread and
        # are answered in order, fast, while no call is running.
        self.session.send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.session.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.session.send({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        started = time.monotonic()
        _, init = self.session.wait_for_id(1, timeout=10)
        _, ping = self.session.wait_for_id(2, timeout=10)
        _, listing = self.session.wait_for_id(3, timeout=10)
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(init["result"]["protocolVersion"], self.server.PROTOCOL_VERSION)
        self.assertEqual(ping.get("result"), {})
        self.assertEqual(
            len(listing["result"]["tools"]), self.server.EXPECTED_TOOL_COUNT
        )
        self.assertEqual(
            [resp.get("id") for _, resp in self.session.received],
            [1, 2, 3],
        )
        self._assert_no_parse_errors()


if __name__ == "__main__":
    unittest.main()
