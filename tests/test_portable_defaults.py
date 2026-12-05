"""Portable foundry defaults (G2/P41, P42).

The one remaining path setting (TCS_REPO_DIR) keeps its Windows
default on Windows only; on Linux/macOS it defaults to unset. An
unset or missing path must warn — never fail silently, and never
report ``Path("").exists()`` (which is True).

VENV_HUB_DIR and OLLAMA_MODELS were deleted in P42 (M44): nothing
ever loaded a venv or a model from them.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio_service.foundry_config import FoundryConfig, _platform_default, check_environment
from studio_service import forge_pipeline


class TestPlatformDefault(unittest.TestCase):
    def test_env_var_wins_on_any_platform(self):
        with mock.patch.dict(os.environ, {"TCS_REPO_DIR": "/somewhere/else"}):
            with mock.patch("os.name", "posix"):
                self.assertEqual(_platform_default("TCS_REPO_DIR", r"C:\Toxic Creationz Studio"), "/somewhere/else")
            with mock.patch("os.name", "nt"):
                self.assertEqual(_platform_default("TCS_REPO_DIR", r"C:\Toxic Creationz Studio"), "/somewhere/else")

    def test_windows_keeps_historical_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TCS_REPO_DIR", None)
            with mock.patch("os.name", "nt"):
                self.assertEqual(_platform_default("TCS_REPO_DIR", r"C:\Toxic Creationz Studio"), r"C:\Toxic Creationz Studio")

    def test_posix_has_no_windows_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TCS_REPO_DIR", None)
            with mock.patch("os.name", "posix"):
                self.assertEqual(_platform_default("TCS_REPO_DIR", r"C:\Toxic Creationz Studio"), "")

    def test_no_windows_defaults_on_this_platform(self):
        # This VM is Linux: the live default must carry no drive letter.
        # Defaults are import-time (as for every other FoundryConfig
        # field), so this asserts the value the import computed from
        # the real process env, which has TCS_REPO_DIR unset.
        self.assertNotEqual(os.name, "nt")
        self.assertNotIn("TCS_REPO_DIR", os.environ)
        cfg = FoundryConfig()
        self.assertEqual(cfg.tcs_repo_dir, "")


class TestMissingPathWarnings(unittest.TestCase):
    def _cfg_with(self, **field_values):
        # Dataclass defaults are import-time, so tests set fields
        # explicitly rather than patching the env after import.
        return FoundryConfig(**field_values)

    def test_unconfigured_path_warns_and_reports_missing(self):
        cfg = self._cfg_with()
        env = check_environment(cfg)
        self.assertEqual(env["paths"], {"tcs_repo_exists": False})
        self.assertEqual(len(env["warnings"]), 1)
        self.assertIn("not configured", env["warnings"][0])
        # No paths in the strings: forge_status surfaces them
        # on the unauthenticated status endpoint (M21/P32).
        self.assertNotIn("/", env["warnings"][0])

    def test_set_but_missing_path_warns_does_not_exist(self):
        cfg = self._cfg_with(tcs_repo_dir="/definitely/not/here/tcs")
        env = check_environment(cfg)
        self.assertFalse(env["paths"]["tcs_repo_exists"])
        self.assertTrue(any("tcs_repo_dir does not exist" in w for w in env["warnings"]))

    def test_existing_path_is_quiet(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg_with(tcs_repo_dir=tmp)
            env = check_environment(cfg)
            self.assertTrue(env["paths"]["tcs_repo_exists"])
            self.assertEqual(env["warnings"], [])

    def test_empty_path_is_not_reported_as_existing(self):
        # Regression guard: Path("").exists() is True, so an
        # unconfigured path must never be probed directly.
        self.assertTrue(Path("").exists())
        cfg = self._cfg_with()
        public = forge_pipeline._public_config(cfg)
        self.assertFalse(public["tcs_repo_dir_exists"])

    def test_forge_status_surfaces_warnings_without_paths(self):
        cfg = self._cfg_with()
        status = forge_pipeline.forge_status(cfg)
        self.assertEqual(status["status"], "ok")
        self.assertIn("warnings", status)
        self.assertEqual(len(status["warnings"]), 1)
        self.assertNotIn("/", status["warnings"][0])

    def test_check_cli_prints_warnings_to_stderr(self):
        env = {k: v for k, v in os.environ.items() if k != "TCS_REPO_DIR"}
        proc = subprocess.run(
            [sys.executable, str(ROOT / "studio_service" / "foundry_config.py"), "--check"],
            capture_output=True, text=True, env=env, timeout=60,
        )
        self.assertEqual(proc.returncode, 0)
        payload = json.loads(proc.stdout)
        self.assertEqual(len(payload["warnings"]), 1)
        self.assertIn("warning: tcs_repo_dir is not configured", proc.stderr)


class TestExampleConfigIsPortable(unittest.TestCase):
    def test_example_config_has_no_windows_drive_letters(self):
        text = (ROOT / "mcp-config.example.json").read_text()
        self.assertNotIn("C:", text)
        self.assertNotIn("D:", text)
        parsed = json.loads(text)
        args = parsed["mcpServers"]["asset-forge"]["args"]
        self.assertTrue(args[0].startswith("/path/to/"))

    def test_example_config_sets_no_dead_vars(self):
        # P42: VENV_HUB_DIR / OLLAMA_MODELS are deleted; the example
        # must not set them (the old example set them to no effect).
        parsed = json.loads((ROOT / "mcp-config.example.json").read_text())
        env = parsed["mcpServers"]["asset-forge"]["env"]
        self.assertNotIn("VENV_HUB_DIR", env)
        self.assertNotIn("OLLAMA_MODELS", env)


if __name__ == "__main__":
    unittest.main()
