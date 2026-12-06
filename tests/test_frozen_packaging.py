"""W3 — PyInstaller --onedir spec + frozen-build blocker fixes.

Proves both code fixes, runnable unfrozen on this Linux VM:

- ``pack_cues`` runs the packer in-process: no subprocess spawn, same
  return envelope (status / returncode / cue_sheet / tailed stdout /
  stderr), dry-run included.
- ``ROOT`` honours the ``VAULT_ROOT`` env override and default outputs
  honour ``VAULT_OUTPUT_DIR`` (``sandboxed_output`` default branch,
  ``BUNDLES_DIR`` / ``FORGE_DIR`` / the MCP session-token file), so a
  frozen service writes outside the bundle dir instead of next to the
  exe. Import-time behaviour is checked in a subprocess, because ROOT
  is computed at import time.
- ``forge-services.spec`` exists, parses, and names both executables,
  the hidden imports, the audited runtime-read data files, and the
  single ``--onedir`` COLLECT.

Offline, stdlib unittest only. No network, no live services, no
PyInstaller run (the frozen smoke test runs on Windows — see
``docs/FORGE_MCP.md``).
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_tools  # noqa: E402
import pack_audio_assets  # noqa: E402
from studio_service.path_sandbox import (  # noqa: E402
    resolve_default_output_dir,
    resolve_vault_root,
    sandboxed_output,
)

RATE = 44100


def _write_wav(path: Path, samples: np.ndarray, rate: int = RATE) -> None:
    pcm = np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


def _sine(freq: float, seconds: float, rms_dbfs: float) -> np.ndarray:
    # Same fixture shape as tests/test_packer_lufs_metadata.py: a -23
    # dBFS RMS 1 kHz sine reads -23.0 LUFS (EBU alignment).
    t = np.arange(int(RATE * seconds), dtype=np.float64) / RATE
    amp = 10.0 ** (rms_dbfs / 20.0) * math.sqrt(2.0)
    return (amp * np.sin(2.0 * math.pi * freq * t)).astype(np.float64)


def _make_pack(tmp: Path):
    """One-cue pack under ``tmp``; returns the cue-sheet path."""
    src_dir = tmp / "src"
    src_dir.mkdir()
    _write_wav(src_dir / "tone.wav", _sine(1000.0, 1.0, -23.0))
    sheet = {
        "pack": "w3test",
        "source_dir": "src",
        "output_dir": "packed",
        "buses": [{"name": "SFX", "send": "Master", "volume_db": -3.0}],
        "cues": [
            {
                "id": "tone",
                "source": "tone.wav",
                "role": "sfx",
                "bus": "SFX",
                "license": "CC0-1.0",
                "source_url": "https://example.invalid/tone",
            }
        ],
    }
    sheet_path = tmp / "cue_sheet.json"
    sheet_path.write_text(json.dumps(sheet), encoding="utf-8")
    return sheet_path


class TestVaultRootOverride(unittest.TestCase):
    def test_resolve_vault_root_env_wins(self):
        with mock.patch.dict(os.environ, {"VAULT_ROOT": "/somewhere/else"}):
            self.assertEqual(resolve_vault_root(ROOT), Path("/somewhere/else"))

    def test_resolve_vault_root_empty_is_unset(self):
        with mock.patch.dict(os.environ, {"VAULT_ROOT": "   "}):
            self.assertEqual(resolve_vault_root(ROOT), ROOT.resolve())

    def test_resolve_vault_root_unset_is_fallback(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VAULT_ROOT", None)
            self.assertEqual(resolve_vault_root(ROOT), ROOT.resolve())

    def test_resolve_default_output_dir_output_var_wins(self):
        with mock.patch.dict(
            os.environ,
            {"VAULT_OUTPUT_DIR": "/out/dir", "VAULT_ROOT": "/vault/root"},
        ):
            self.assertEqual(
                resolve_default_output_dir(ROOT), Path("/out/dir")
            )

    def test_resolve_default_output_dir_vault_root_next(self):
        with mock.patch.dict(os.environ, {"VAULT_ROOT": "/vault/root"}, clear=False):
            os.environ.pop("VAULT_OUTPUT_DIR", None)
            self.assertEqual(
                resolve_default_output_dir(ROOT),
                Path("/vault/root/generated_bundles"),
            )

    def test_resolve_default_output_dir_unset_is_root_generated_bundles(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VAULT_OUTPUT_DIR", None)
            os.environ.pop("VAULT_ROOT", None)
            self.assertEqual(
                resolve_default_output_dir(ROOT),
                ROOT.resolve() / "generated_bundles",
            )

    def test_sandboxed_output_default_honours_output_dir(self):
        with mock.patch.dict(os.environ, {"VAULT_OUTPUT_DIR": "/out/dir"}):
            self.assertEqual(
                sandboxed_output(None, "bgm", ROOT), Path("/out/dir/bgm")
            )
            self.assertEqual(
                sandboxed_output("", "bgm", ROOT), Path("/out/dir/bgm")
            )

    def test_sandboxed_output_explicit_value_still_sandboxed(self):
        # The override only moves the DEFAULT; an explicit caller value
        # still goes through sandboxed_path under the vault root (M45).
        with mock.patch.dict(os.environ, {"VAULT_OUTPUT_DIR": "/out/dir"}):
            self.assertEqual(
                sandboxed_output("custom", "bgm", ROOT),
                ROOT.resolve() / "custom",
            )

    def test_module_roots_honour_env_at_import_time(self):
        # ROOT is computed at import time, so the override is proven in
        # a fresh interpreter, not by reloading the already-imported
        # modules in this process.
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            env["VAULT_ROOT"] = tmp
            env["VAULT_OUTPUT_DIR"] = str(Path(tmp) / "out")
            code = (
                "import sys; sys.path.insert(0, '.'); sys.path.insert(0, 'tools');"
                "import studio_service.forge_pipeline as fp;"
                "import audio_studio_tools as ast;"
                "import studio_service.android_apk_bundle as ab;"
                "import audio_studio_mcp_server as mcp;"
                "print(fp.ROOT); print(ast.ROOT); print(ab.BUNDLES_DIR);"
                "print(mcp.SESSION_TOKEN_FILE)"
            )
            proc = subprocess.run(
                [sys.executable, "-c", code],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.strip().splitlines()
            self.assertEqual(lines[0], tmp)
            self.assertEqual(lines[1], tmp)
            self.assertEqual(lines[2], str(Path(tmp) / "out"))
            self.assertEqual(lines[3], str(Path(tmp) / "out" / ".mcp_http_token"))


class TestPackCuesInProcess(unittest.TestCase):
    def _pack_via_tool(self, tmp: Path, arguments: dict):
        # Mock both ROOTs at the same tmp dir (the in-process packer
        # must agree with its caller on the vault root) and point the
        # license file at tmp so no repo file is touched.
        with (
            mock.patch.object(audio_studio_tools, "ROOT", tmp),
            mock.patch.object(pack_audio_assets, "ROOT", tmp),
            mock.patch.object(
                pack_audio_assets,
                "LICENSES_MD_PATH",
                tmp / "THIRD_PARTY_LICENSES.md",
            ),
            mock.patch.object(
                audio_studio_tools.subprocess,
                "run",
                side_effect=AssertionError(
                    "pack_cues must not spawn a subprocess"
                ),
            ) as run_mock,
        ):
            result = audio_studio_tools.pack_cues(arguments)
        run_mock.assert_not_called()
        return result

    def test_pack_cues_packs_without_subprocess_spawn(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            _make_pack(tmp)
            result = self._pack_via_tool(tmp, {"cue_sheet": "cue_sheet.json"})
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["returncode"], 0)
            self.assertEqual(result["cue_sheet"], "cue_sheet.json")
            self.assertIn("PACKED: tone", result["stdout"])
            manifest = json.loads(
                (tmp / "packed" / "audio_manifest.json").read_text()
            )
            self.assertEqual(len(manifest["cues"]), 1)
            self.assertTrue((tmp / "packed" / "tone.wav").exists())

    def test_pack_cues_dry_run_without_subprocess_spawn(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            _make_pack(tmp)
            result = self._pack_via_tool(
                tmp, {"cue_sheet": "cue_sheet.json", "dry_run": True}
            )
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["returncode"], 0)
            self.assertIn("DRY RUN: 1 cues", result["stdout"])
            self.assertFalse((tmp / "packed").exists())

    def test_pack_cues_missing_source_is_error_not_crash(self):
        # The in-process path must keep the old error envelope when the
        # packer fails (missing source WAV -> returncode 1), not raise
        # out of the tool call.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            sheet_path = _make_pack(tmp)
            (tmp / "src" / "tone.wav").unlink()
            result = self._pack_via_tool(tmp, {"cue_sheet": "cue_sheet.json"})
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["returncode"], 1)
            self.assertIn("MISSING", result["stderr"])

    def test_packer_main_accepts_argv(self):
        # W3: pack_cues calls main(argv); the CLI (main() with no argv)
        # must keep parsing sys.argv as before.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            sheet_path = _make_pack(tmp)
            with (
                mock.patch.object(pack_audio_assets, "ROOT", tmp),
                mock.patch.object(
                    pack_audio_assets,
                    "LICENSES_MD_PATH",
                    tmp / "THIRD_PARTY_LICENSES.md",
                ),
            ):
                self.assertEqual(
                    pack_audio_assets.main(
                        ["--dry-run", "--cue-sheet", str(sheet_path)]
                    ),
                    0,
                )


class TestForgeServicesSpec(unittest.TestCase):
    def _spec_text(self) -> str:
        spec_path = ROOT / "forge-services.spec"
        self.assertTrue(spec_path.exists(), "forge-services.spec is missing")
        return spec_path.read_text(encoding="utf-8")

    def test_spec_parses(self):
        compile(self._spec_text(), "forge-services.spec", "exec")

    def test_spec_builds_both_executables(self):
        text = self._spec_text()
        self.assertIn("tools/audio_studio_mcp_server.py", text)
        self.assertIn("studio_service/vault_rest_api.py", text)
        self.assertIn('name="audio_studio_mcp_server"', text)
        self.assertIn('name="vault_rest_api"', text)

    def test_spec_is_onedir_console(self):
        text = self._spec_text()
        self.assertIn("COLLECT(", text)
        self.assertIn('name="forge-services"', text)
        # Both EXE() calls are console mode; the docstring mentions
        # console=True once, so count the code form (trailing comma).
        self.assertEqual(text.count("console=True,"), 2)

    def test_spec_hidden_imports_and_pathex(self):
        text = self._spec_text()
        for name in ('"numpy"', '"PIL"', '"pack_audio_assets"'):
            self.assertIn(name, text)
        # tools/ is not a package: the top-level
        # `from audio_studio_tools import ...` resolves via pathex.
        self.assertIn('SPEC_ROOT / "tools"', text)

    def test_spec_bundles_audited_runtime_data_files(self):
        text = self._spec_text()
        for name in (
            "packs.json",
            "pyproject.toml",
            "THIRD_PARTY_LICENSES.md",
            "cue_sheet.json",
        ):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
