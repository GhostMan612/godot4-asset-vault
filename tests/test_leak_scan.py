"""Leak-scan gate (G5).

- ``python tools/leak_scan.py`` exits 0 on the current tree.
- A planted token in a scratch file is caught (one finding per pattern
  family, and ``main()`` exits 1 on it).
- Documented placeholder / example tokens do not false-positive.
- The ``--staged`` path the pre-commit hook uses is exercised end to
  end in a throwaway git repo.

Planted tokens are built by concatenation (``"ghp_" + "A" * 36``), never
written as literals: a literal token in this file would itself trip the
scanner, which is exactly the property under test.
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_SPEC = importlib.util.spec_from_file_location(
    "leak_scan", ROOT / "tools" / "leak_scan.py"
)
leak_scan = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(leak_scan)

# One planted token per pattern family, built dynamically (see module docstring).
PLANTED = {
    "github-pat": "ghp_" + "A" * 36,
    "github-fine-grained-pat": "github_pat_" + "B" * 22 + "_" + "C" * 59,
    "slack-token": "xoxb-" + "123456789012-123456789012-AbCdEfGhIjKlMnOpQrStUv",
    "aws-access-key": "AKIA" + "A" * 16,
    "google-api-key": "AIza" + "D" * 35,
    "openai-key": "sk-" + "E" * 48,
    "stripe-key": "sk_live_" + "F" * 24,
    "private-key": "-----BEGIN " + "RSA " + "PRIVATE KEY-----",
    "jwt": "eyJ" + "G" * 10 + ".eyJ" + "H" * 10,
    "secret-assignment": 'api_key = "' + "I" * 32 + '"',
}


def _planted_file(tmpdir, name="scratch.txt", token=None):
    path = Path(tmpdir) / name
    path.write_text(f"token = {token}\n", encoding="utf-8")
    return path


class TestLeakScanPatterns(unittest.TestCase):
    def test_planted_token_per_pattern_is_caught(self):
        for name, token in PLANTED.items():
            with self.subTest(pattern=name):
                findings = leak_scan.scan_text(f"token = {token}\n", Path("x.txt"))
                self.assertEqual(len(findings), 1, findings)
                self.assertEqual(findings[0].pattern, name)

    def test_planted_ghp_token_in_scratch_file_is_caught(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _planted_file(tmpdir, token=PLANTED["github-pat"])
            findings = leak_scan.scan_file(path)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].pattern, "github-pat")
            self.assertEqual(findings[0].line_no, 1)
            self.assertEqual(leak_scan.main([str(path)]), 1)

    def test_clean_text_and_clean_file_are_clean(self):
        self.assertEqual(leak_scan.scan_text("nothing secret here\n", Path("x.txt")), [])
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "clean.txt"
            path.write_text("api_key = \"example-placeholder\"\n", encoding="utf-8")
            self.assertEqual(leak_scan.scan_file(path), [])
            self.assertEqual(leak_scan.main([str(path)]), 0)

    def test_placeholder_lines_do_not_false_positive(self):
        for marker in ("example", "placeholder", "changeme", "xxx", "dummy"):
            with self.subTest(marker=marker):
                line = f"# {marker}: ghp_" + "A" * 36 + "\n"
                self.assertEqual(leak_scan.scan_text(line, Path("x.txt")), [])

    def test_bare_prefix_in_prose_is_not_a_token(self):
        # "ghp_" alone, and a short suffix, are not a PAT shape.
        self.assertEqual(leak_scan.scan_text("see ghp_ tokens\n", Path("x.txt")), [])
        self.assertEqual(leak_scan.scan_text("ghp_" + "A" * 10 + "\n", Path("x.txt")), [])

    def test_lowercase_phrase_fixture_is_not_a_secret(self):
        # test_rest_auth_bind.py:78 uses exactly this fixture value.
        line = '_cfg(vault_api_key="super-secret-value")\n'
        self.assertEqual(leak_scan.scan_text(line, Path("x.txt")), [])
        real = '_cfg(vault_api_key="' + "SuperSecret9Value1234" + '")\n'
        findings = leak_scan.scan_text(real, Path("x.txt"))
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].pattern, "secret-assignment")

    def test_binary_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "blob.bin"
            path.write_bytes(b"\x00\x01\x02" + PLANTED["github-pat"].encode())
            self.assertEqual(leak_scan.scan_file(path), [])
            self.assertEqual(leak_scan.main([str(path)]), 0)

    def test_finding_never_prints_the_secret(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _planted_file(tmpdir, token=PLANTED["github-pat"])
            findings = leak_scan.scan_file(path)
            self.assertEqual(len(findings), 1)
            self.assertNotIn(PLANTED["github-pat"], findings[0].preview)
            self.assertTrue(findings[0].preview.endswith("..."))


class TestLeakScanTree(unittest.TestCase):
    def test_current_tree_scans_clean(self):
        # The G5 acceptance: the scanner exits 0 on current main.
        self.assertEqual(leak_scan.main([]), 0)
        # Guard against this file's own literals tripping the scanner:
        # main([]) scans tracked files only, so an untracked test file
        # would pass here and fail after merge. Scan this file directly.
        self.assertEqual(leak_scan.scan_file(Path(__file__)), [])

    def test_staged_scan_catches_planted_token(self):
        if shutil.which("git") is None:
            self.skipTest("git not available")
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
            subprocess.run(["git", "init", "-q", str(root)], check=True, env=env)
            (root / "clean.txt").write_text("clean\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "clean.txt"],
                           check=True, env=env)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "clean"],
                           check=True, env=env)
            _planted_file(tmpdir, name="planted.txt", token=PLANTED["github-pat"])
            subprocess.run(["git", "-C", str(root), "add", "planted.txt"],
                           check=True, env=env)
            self.assertEqual(
                leak_scan.main(["--staged", "--root", str(root)]), 1
            )
            subprocess.run(["git", "-C", str(root), "reset", "-q", "HEAD"],
                           check=True, env=env)
            (root / "planted.txt").unlink()
            self.assertEqual(
                leak_scan.main(["--staged", "--root", str(root)]), 0
            )


if __name__ == "__main__":
    unittest.main()
