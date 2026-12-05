"""Portable foundry defaults (G2/P41).

The three path settings (VENV_HUB_DIR, OLLAMA_MODELS, TCS_REPO_DIR)
keep their Windows defaults on Windows only; on Linux/macOS they
default to unset. An unset or missing path must warn — never fail
silently, and never report ``Path("").exists()`` (which is True).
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
        with mock.patch.dict(os.environ, {"VENV_HUB_DIR": "/somewhere/else"}):
            with mock.patch("os.name", "posix"):
                self.assertEqual(_platform_default("VENV_HUB_DIR", r"C:\venv-hub"), "/somewhere/else")
            with mock.patch("os.name", "nt"):
                self.assertEqual(_platform_default("VENV_HUB_DIR", r"C:\venv-hub"), "/somewhere/else")

    def test_windows_keeps_historical_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VENV_HUB_DIR", None)
            with mock.patch("os.name", "nt"):
                self.assertEqual(_platform_default("VENV_HUB_DIR", r"C:\venv-hub"), r"C:\venv-hub")

    def test_posix_has_no_windows_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VENV_HUB_DIR", None)
            with mock.patch("os.name", "posix"):
                self.assertEqual(_platform_default("VENV_HUB_DIR", r"C:\venv-hub"), "")

    def test_no_windows_defaults_on_this_platform(self):
        # This VM is Linux: the live defaults must carry no drive letter.
        # Defaults are import-time (as for every other FoundryConfig
        # field), so this asserts the value the import computed from
        # the real process env, which has none of the three vars set.
        self.assertNotEqual(os.name, "nt")
        for var in ("VENV_HUB_DIR", "OLLAMA_MODELS", "TCS_REPO_DIR"):
            self.assertNotIn(var, os.environ)
        cfg = FoundryConfig()
        for field in ("venv_hub_dir", "ollama_models_dir", "tcs_repo_dir"):
            self.assertEqual(getattr(cfg, field), "", field)


class TestMissingPathWarnings(unittest.TestCase):
    def _cfg_with(self, **field_values):
        # Dataclass defaults are import-time, so tests set fields
        # explicitly rather than patching the env after import.
        return FoundryConfig(**field_values)

    def test_unconfigured_paths_warn_and_report_missing(self):
        cfg = self._cfg_with()
        env = check_environment(cfg)
        self.assertEqual(
            env["paths"],
            {"venv_hub_exists": False, "ollama_models_exists": False, "tcs_repo_exists": False},
        )
        self.assertEqual(len(env["warnings"]), 3)
        for warning in env["warnings"]:
            self.assertIn("not configured", warning)
            # No paths in the strings: forge_status surfaces them
            # on the unauthenticated status endpoint (M21/P32).
            self.assertNotIn("/", warning)

    def test_set_but_missing_path_warns_does_not_exist(self):
        cfg = self._cfg_with(venv_hub_dir="/definitely/not/here/venv-hub")
        env = check_environment(cfg)
        self.assertFalse(env["paths"]["venv_hub_exists"])
        self.assertTrue(any("venv_hub_dir does not exist" in w for w in env["warnings"]))

    def test_existing_path_is_quiet(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg_with(venv_hub_dir=tmp)
            env = check_environment(cfg)
            self.assertTrue(env["paths"]["venv_hub_exists"])
            self.assertFalse(any("venv_hub_dir" in w for w in env["warnings"]))

    def test_empty_path_is_not_reported_as_existing(self):
        # Regression guard: Path("").exists() is True, so an
        # unconfigured path must never be probed directly.
        self.assertTrue(Path("").exists())
        cfg = self._cfg_with()
        public = forge_pipeline._public_config(cfg)
        self.assertFalse(public["venv_hub_dir_exists"])
        self.assertFalse(public["ollama_models_dir_exists"])
        self.assertFalse(public["tcs_repo_dir_exists"])

    def test_forge_status_surfaces_warnings_without_paths(self):
        cfg = self._cfg_with()
        status = forge_pipeline.forge_status(cfg)
        self.assertEqual(status["status"], "ok")
        self.assertIn("warnings", status)
        self.assertEqual(len(status["warnings"]), 3)
        for warning in status["warnings"]:
            self.assertNotIn("/", warning)

    def test_check_cli_prints_warnings_to_stderr(self):
        env = {k: v for k, v in os.environ.items() if k not in ("VENV_HUB_DIR", "OLLAMA_MODELS", "TCS_REPO_DIR")}
        proc = subprocess.run(
            [sys.executable, str(ROOT / "studio_service" / "foundry_config.py"), "--check"],
            capture_output=True, text=True, env=env, timeout=60,
        )
        self.assertEqual(proc.returncode, 0)
        payload = json.loads(proc.stdout)
        self.assertEqual(len(payload["warnings"]), 3)
        self.assertIn("warning: venv_hub_dir is not configured", proc.stderr)


class TestExampleConfigIsPortable(unittest.TestCase):
    def test_example_config_has_no_windows_drive_letters(self):
        text = (ROOT / "mcp-config.example.json").read_text()
        self.assertNotIn("C:", text)
        self.assertNotIn("D:", text)
        parsed = json.loads(text)
        args = parsed["mcpServers"]["asset-forge"]["args"]
        self.assertTrue(args[0].startswith("/path/to/"))


if __name__ == "__main__":
    unittest.main()
