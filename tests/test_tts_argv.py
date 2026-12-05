"""P01 TTS argv construction (B1 fix): MCP text is data, never shell syntax.

A fake TTS backend (a small Python script) records the exact argv it was
invoked with, so the tests prove malicious text arrives as one literal
argument and is never executed. No piper, no shell, no network.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_tools  # noqa: E402

FAKE_TTS = '''\
import json, os, sys
log = os.environ["FAKE_TTS_LOG"]
record = {"argv": sys.argv[1:], "stdin": sys.stdin.read()}
with open(log, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(record) + "\\n")
'''

MALICIOUS_TEXT = 'hello"; rm -rf /; echo pwned $(touch /tmp/p12_tts_pwned) `id`'


class TtsTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.fake = self.tmp / "fake_tts.py"
        self.fake.write_text(FAKE_TTS, encoding="utf-8")
        self.log = self.tmp / "calls.jsonl"
        self.marker = Path("/tmp/p12_tts_pwned")
        if self.marker.exists():
            self.marker.unlink()
        # Point the module's vault ROOT at the temp dir so sandboxed
        # out_paths stay inside it and nothing is written to the repo.
        self._root_patch = mock.patch.object(audio_studio_tools, "ROOT", self.tmp)
        self._root_patch.start()
        self.addCleanup(self._root_patch.stop)
        self.addCleanup(self._tmp.cleanup)

    def _read_calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_malicious_text_arrives_as_one_literal_argv_token(self):
        template = (
            f"{sys.executable} {self.fake} --voice {{voice}} --out {{out}} --text {{text}}"
        )
        with mock.patch.dict(os.environ, {"TTS_COMMAND": template, "FAKE_TTS_LOG": str(self.log)}):
            result = audio_studio_tools.tts_synthesize(
                {"text": MALICIOUS_TEXT, "out_path": "out/tts.wav", "voice": "en_US-lessac-medium"}
            )
        self.assertEqual(result["status"], "ok")
        calls = self._read_calls()
        self.assertEqual(len(calls), 1)
        argv = calls[0]["argv"]
        # The whole malicious string is a single argv element: no shell
        # splitting, no substitution, no execution.
        self.assertIn(MALICIOUS_TEXT, argv)
        self.assertEqual(argv.count(MALICIOUS_TEXT), 1)
        self.assertFalse(self.marker.exists(), "malicious text was executed!")

    def test_text_without_placeholder_is_fed_on_stdin_verbatim(self):
        template = f"{sys.executable} {self.fake} --voice {{voice}} --out {{out}}"
        with mock.patch.dict(os.environ, {"TTS_COMMAND": template, "FAKE_TTS_LOG": str(self.log)}):
            result = audio_studio_tools.tts_synthesize(
                {"text": MALICIOUS_TEXT, "out_path": "out/tts.wav"}
            )
        self.assertEqual(result["status"], "ok")
        calls = self._read_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["stdin"], MALICIOUS_TEXT)
        self.assertNotIn(MALICIOUS_TEXT, calls[0]["argv"])
        self.assertFalse(self.marker.exists(), "malicious text was executed!")

    def test_backend_unavailable_when_no_piper_and_no_command(self):
        env = dict(os.environ)
        env.pop("TTS_COMMAND", None)
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(
            "shutil.which", return_value=None
        ):
            result = audio_studio_tools.tts_synthesize(
                {"text": "hello", "out_path": "out/tts.wav"}
            )
        self.assertEqual(result["status"], "backend_unavailable")

    def test_failing_backend_reports_error_not_ok(self):
        template = f"{sys.executable} -c \"import sys; sys.exit(3)\""
        with mock.patch.dict(os.environ, {"TTS_COMMAND": template}):
            result = audio_studio_tools.tts_synthesize(
                {"text": "hello", "out_path": "out/tts.wav"}
            )
        self.assertEqual(result["status"], "error")


if __name__ == "__main__":
    unittest.main()
