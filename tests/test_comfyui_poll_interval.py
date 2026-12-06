"""Tests for R28 (m11): ComfyUI poll interval backoff.

The old loop slept a fixed 1.0 s between history polls, adding up to
1 s of latency per image. The new loop polls every 0.25 s for the
first ~10 s, then backs off to 1.0 s; the overall deadline is
unchanged.

Shape tests drive ``generate_via_comfyui`` with a fake clock (sleep
advances it, ``_http_json`` is stubbed) so the exact sleep sequence
is asserted without waiting real seconds. Two integration tests run
the same function against a real local HTTP stub server (no live
ComfyUI exists on this machine) to prove the wiring end to end.
"""

import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import local_image_backend  # noqa: E402

PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)

PROMPT_ID = "stub-1"


def _history_with_image():
    return {
        PROMPT_ID: {
            "outputs": {
                "9": {
                    "images": [
                        {"filename": "out.png", "subfolder": "", "type": "output"}
                    ]
                }
            }
        }
    }


class PollIntervalTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(local_image_backend.POLL_INTERVAL_FAST_S, 0.25)
        self.assertEqual(local_image_backend.POLL_INTERVAL_SLOW_S, 1.0)
        self.assertEqual(local_image_backend.POLL_FAST_WINDOW_S, 10.0)

    def test_fast_early(self):
        for elapsed in (0.0, 0.25, 5.0, 9.999):
            self.assertEqual(
                local_image_backend.poll_interval_s(elapsed), 0.25,
                f"elapsed={elapsed}",
            )

    def test_slow_after_window(self):
        for elapsed in (10.0, 10.001, 30.0, 300.0):
            self.assertEqual(
                local_image_backend.poll_interval_s(elapsed), 1.0,
                f"elapsed={elapsed}",
            )


class FakeClock:
    """A clock that only advances when the code under test sleeps."""

    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeClockPollTests(unittest.TestCase):
    def _run(self, ready_at: float | None, poll_timeout_s: int):
        """Run generate_via_comfyui under the fake clock.

        ``ready_at`` is the fake time the stub history starts returning
        an image (None = never). Returns (clock, result-or-raised).
        """
        clock = FakeClock()

        def fake_http_json(url, payload=None, timeout=30):
            if url.endswith("/prompt"):
                return {"prompt_id": PROMPT_ID}
            if "/history/" in url:
                return _history_with_image() if (
                    ready_at is not None and clock.now >= ready_at
                ) else {}
            raise AssertionError(f"unexpected url {url}")

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return PNG_1X1

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sheet.png"
            with (
                mock.patch("time.monotonic", side_effect=clock.monotonic),
                mock.patch("time.sleep", side_effect=clock.sleep),
                mock.patch.object(
                    local_image_backend, "_http_json", side_effect=fake_http_json
                ),
                mock.patch("urllib.request.urlopen", return_value=FakeResp()),
            ):
                try:
                    res = local_image_backend.generate_via_comfyui(
                        prompt="test",
                        negative_prompt="",
                        output_path=out,
                        width=64,
                        height=64,
                        steps=1,
                        cfg=1.0,
                        seed=1,
                        comfy_url="http://127.0.0.1:9",
                        checkpoint="stub.safetensors",
                        poll_timeout_s=poll_timeout_s,
                    )
                    outcome: object = res
                except TimeoutError as exc:
                    outcome = exc
            self.assertTrue(out.is_file() or isinstance(outcome, TimeoutError))
        return clock, outcome

    def test_fast_job_picked_up_at_first_quarter_second(self):
        # Image ready at fake t=0.1: old fixed-1.0 s cadence picked it up
        # at t=1.0; the fast cadence picks it up at t=0.25 (0.75 s sooner).
        clock, outcome = self._run(ready_at=0.1, poll_timeout_s=300)
        self.assertIsInstance(outcome, dict)
        self.assertEqual(outcome["status"], "ok")
        self.assertEqual(clock.sleeps, [0.25])
        self.assertEqual(clock.now, 0.25)

    def test_backoff_shape_over_twelve_seconds(self):
        # Never ready, 12 s timeout: 0.25 s sleeps until fake t=10,
        # then 1.0 s sleeps — 40 fast + 2 slow = 12 s total.
        clock, outcome = self._run(ready_at=None, poll_timeout_s=12)
        self.assertIsInstance(outcome, TimeoutError)
        self.assertEqual(clock.sleeps[:40], [0.25] * 40)
        self.assertEqual(clock.sleeps[40:], [1.0, 1.0])
        self.assertEqual(len(clock.sleeps), 42)
        self.assertEqual(clock.now, 12.0)

    def test_timeout_deadline_unchanged(self):
        # Never ready, 3 s timeout: still raises TimeoutError at the
        # same deadline, naming the timeout; only the poll spacing
        # changed (12 x 0.25 s instead of 3 x 1.0 s).
        clock, outcome = self._run(ready_at=None, poll_timeout_s=3)
        self.assertIsInstance(outcome, TimeoutError)
        self.assertIn("within 3s", str(outcome))
        self.assertEqual(clock.sleeps, [0.25] * 12)
        self.assertEqual(clock.now, 3.0)


class StubComfyUIServer:
    """Minimal in-process ComfyUI stand-in: /prompt, /history, /view."""

    def __init__(self, ready_after_s: float):
        self.started = time.monotonic()
        self.ready_after_s = ready_after_s
        self.history_hits: list[float] = []

    def ready(self) -> bool:
        return time.monotonic() - self.started >= self.ready_after_s

    def __enter__(self):
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _json(self, obj, code=200):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                if self.path == "/prompt":
                    self._json({"prompt_id": PROMPT_ID})
                else:
                    self._json({"error": "not found"}, code=404)

            def do_GET(self):
                if self.path.startswith("/history/"):
                    state.history_hits.append(time.monotonic())
                    self._json(_history_with_image() if state.ready() else {})
                elif self.path.startswith("/view"):
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(PNG_1X1)))
                    self.end_headers()
                    self.wfile.write(PNG_1X1)
                else:
                    self._json({"error": "not found"}, code=404)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        return False


class StubServerPollTests(unittest.TestCase):
    def _generate(self, stub: StubComfyUIServer, poll_timeout_s: int):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sheet.png"
            t0 = time.monotonic()
            try:
                res = local_image_backend.generate_via_comfyui(
                    prompt="test",
                    negative_prompt="",
                    output_path=out,
                    width=64,
                    height=64,
                    steps=1,
                    cfg=1.0,
                    seed=1,
                    comfy_url=stub.base,
                    checkpoint="stub.safetensors",
                    poll_timeout_s=poll_timeout_s,
                )
                outcome: object = res
            except TimeoutError as exc:
                outcome = exc
            elapsed = time.monotonic() - t0
            wrote = out.is_file()
        return elapsed, outcome, wrote

    def test_stub_fast_job_picked_up(self):
        # Image ready 0.1 s after server start; end-to-end over real
        # HTTP the pickup must land well inside the old ~1 s floor.
        # Bound is generous (loaded CI-less VM) — the exact 0.25 s
        # cadence is pinned by the fake-clock tests above.
        with StubComfyUIServer(ready_after_s=0.1) as stub:
            elapsed, outcome, wrote = self._generate(stub, poll_timeout_s=30)
        self.assertIsInstance(outcome, dict)
        self.assertEqual(outcome["status"], "ok")
        self.assertTrue(wrote)
        self.assertLess(elapsed, 2.0)
        self.assertGreater(len(stub.history_hits), 0)

    def test_stub_timeout_path_unchanged(self):
        # Stub never answers: same TimeoutError at the same deadline.
        with StubComfyUIServer(ready_after_s=10**9) as stub:
            elapsed, outcome, wrote = self._generate(stub, poll_timeout_s=2)
        self.assertIsInstance(outcome, TimeoutError)
        self.assertIn("within 2s", str(outcome))
        self.assertFalse(wrote)
        self.assertGreaterEqual(elapsed, 2.0)
        self.assertLess(elapsed, 3.0)
        # Fast cadence polls far more often than the old 1.0 s one
        # (old: ~2 polls in 2 s); the deadline itself did not move.
        self.assertGreater(len(stub.history_hits), 4)


if __name__ == "__main__":
    unittest.main()
