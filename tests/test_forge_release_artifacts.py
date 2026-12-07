"""W1: forge outputs carry SHA256SUMS.txt + VERSION.txt, and the manifest
records the vault version, the git SHA, and the license (W1a amendment).

Acceptance (from the Track 5 plan):
- ``sha256sum -c SHA256SUMS.txt`` passes on a procedural forge run;
- every SHA256SUMS.txt line's hash matches forge_manifest.json's
  per-artifact ``sha256``; the ZIP line matches ``zip_sha256``;
- ``VERSION.txt`` content matches the pyproject.toml version +
  ``git rev-parse HEAD``;
- the manifest carries top-level ``license == "MIT AND CC0-1.0"`` and
  per-file ``license == "CC0-1.0"`` where known.

Forge runs use the procedural backend (offline, deterministic seed);
each integration forge takes ~15 s on this VM. The output root must
live inside the repo (path sandbox), so forges go to a scratch dir
under generated_bundles/ (git-ignored) and are removed afterwards —
same pattern as the R24 summary-response tests.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import studio_service.forge_pipeline as forge_pipeline  # noqa: E402
from studio_service.forge_pipeline import (  # noqa: E402
    FORGE_ARTIFACT_LICENSE,
    FORGE_LICENSE,
    _collect_artifacts,
    _git_sha,
    _vault_version,
    forge_full_package,
)

BRIEF = "W1 release-artifacts pack: tactical sci-fi UI"
APP = "W1Pack"
PACKAGE_ID = "com.w1.pack"


def _pyproject_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as f:
        return str(tomllib.load(f)["project"]["version"])


def _head_sha() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout.strip()


class TestVaultVersionHelpers(unittest.TestCase):
    def test_version_matches_pyproject_and_is_semver(self):
        version = _vault_version()
        self.assertEqual(version, _pyproject_version())
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")

    def test_git_sha_matches_head(self):
        self.assertEqual(_git_sha(), _head_sha())
        self.assertRegex(_git_sha(), r"^[0-9a-f]{40}$")

    def test_helpers_fall_back_to_unknown_without_repo(self):
        # A directory with no pyproject.toml and no .git: both helpers
        # must degrade to "unknown" instead of raising, so a forge run
        # never fails on version lookup.
        # W3 split the roots: _vault_version() reads ROOT (pyproject)
        # while _git_sha() runs git with cwd=_CODE_ROOT, so both names
        # must point at the empty dir for the fallback to engage.
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(forge_pipeline, "ROOT", Path(tmp)),
                mock.patch.object(forge_pipeline, "_CODE_ROOT", Path(tmp)),
            ):
                self.assertEqual(_vault_version(), "unknown")
                self.assertEqual(_git_sha(), "unknown")


class TestCollectArtifactsLicense(unittest.TestCase):
    def test_non_self_entries_carry_cc0_and_self_entry_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            (stage / "sprite.png").write_bytes(b"\x89PNG fake")
            (stage / "forge_manifest.json").write_text("{}\n", encoding="utf-8")
            entries = _collect_artifacts(stage)
            self_entry = [e for e in entries if e["path"] == "forge_manifest.json"]
            self.assertEqual(self_entry, [{"path": "forge_manifest.json", "self": True}])
            self.assertNotIn("license", self_entry[0])
            others = [e for e in entries if e["path"] != "forge_manifest.json"]
            self.assertEqual(len(others), 1)
            self.assertEqual(others[0]["license"], FORGE_ARTIFACT_LICENSE)
            self.assertEqual(others[0]["license"], "CC0-1.0")


class TestForgeReleaseArtifacts(unittest.TestCase):
    """One procedural forge run shared by the release-artifact checks."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="w1-release-", dir=ROOT / "generated_bundles"))
        cls.result = forge_full_package(
            BRIEF,
            app_name=APP,
            package_id=PACKAGE_ID,
            backend="procedural",
            seed=11,
            output_root=str(cls.tmp),
        )
        cls.out_dir = Path(cls.result["output_dir"])
        cls.manifest = json.loads((cls.out_dir / "forge_manifest.json").read_text(encoding="utf-8"))
        cls.sums_path = cls.out_dir / "SHA256SUMS.txt"
        cls.sums_lines = cls.sums_path.read_text(encoding="utf-8").splitlines()

    @classmethod
    def tearDownClass(cls):
        # The ZIP lives in out_dir.parent (generated_bundles/), not
        # inside tmp, so remove it explicitly alongside the scratch dir.
        Path(cls.result["zip_path"]).unlink(missing_ok=True)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_sha256sums_file_exists_and_verifies_with_stock_tool(self):
        self.assertTrue(self.sums_path.is_file(), "SHA256SUMS.txt missing from forge outputs")
        if shutil.which("sha256sum") is None:
            self.skipTest("sha256sum not installed")
        proc = subprocess.run(
            ["sha256sum", "-c", "SHA256SUMS.txt"],
            cwd=self.out_dir,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("FAILED", proc.stdout)

    def test_every_sums_line_matches_manifest_or_zip(self):
        by_path = {e["path"]: e for e in self.manifest["artifacts"]}
        hashed = [e for e in self.manifest["artifacts"] if "sha256" in e]
        # One line per hashed artifact plus one line for the ZIP.
        self.assertEqual(len(self.sums_lines), len(hashed) + 1)
        seen = set()
        for line in self.sums_lines:
            # Standard two-column format: "<sha256>  <relative-path>".
            match = re.fullmatch(r"([0-9a-f]{64})  (\S+)", line)
            self.assertIsNotNone(match, f"malformed SHA256SUMS.txt line: {line!r}")
            digest, rel = match.groups()
            self.assertNotIn(rel, seen, f"duplicate line for {rel}")
            seen.add(rel)
            if rel.startswith("../"):
                # The ZIP lives in out_dir.parent; its line matches zip_sha256.
                self.assertEqual(rel, f"../{Path(self.manifest['zip_path']).name}")
                self.assertEqual(digest, self.manifest["zip_sha256"])
            else:
                entry = by_path[rel]
                self.assertEqual(digest, entry["sha256"], rel)
                # The recorded hash verifies against the file on disk.
                self.assertEqual(
                    digest,
                    hashlib.sha256((self.out_dir / rel).read_bytes()).hexdigest(),
                    rel,
                )
        # The manifest's self entry (no hash) is excluded, and the
        # checksums file itself is excluded — it cannot hash itself.
        self.assertNotIn("forge_manifest.json", seen)
        self.assertNotIn("SHA256SUMS.txt", seen)

    def test_version_txt_matches_pyproject_and_git_head(self):
        version_path = self.out_dir / "VERSION.txt"
        self.assertTrue(version_path.is_file(), "VERSION.txt missing from forge outputs")
        lines = version_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], _pyproject_version())
        self.assertEqual(lines[1], _head_sha())

    def test_version_txt_is_a_manifest_artifact(self):
        entries = [e for e in self.manifest["artifacts"] if e["path"] == "VERSION.txt"]
        self.assertEqual(len(entries), 1)
        fp = self.out_dir / "VERSION.txt"
        self.assertEqual(entries[0]["sha256"], hashlib.sha256(fp.read_bytes()).hexdigest())
        self.assertEqual(entries[0]["bytes"], fp.stat().st_size)

    def test_manifest_carries_version_git_sha_and_license(self):
        self.assertEqual(self.manifest["version"], _pyproject_version())
        self.assertEqual(self.manifest["git_sha"], _head_sha())
        self.assertEqual(self.manifest["license"], FORGE_LICENSE)
        self.assertEqual(self.manifest["license"], "MIT AND CC0-1.0")
        self.assertEqual(self.manifest["sha256sums_path"], str(self.sums_path))
        self.assertEqual(self.manifest["version_txt_path"], str(self.out_dir / "VERSION.txt"))

    def test_every_hashed_artifact_carries_cc0_license(self):
        for entry in self.manifest["artifacts"]:
            if entry.get("self") is True:
                self.assertNotIn("license", entry)
                self.assertNotIn("sha256", entry)
            else:
                self.assertEqual(entry["license"], "CC0-1.0", entry["path"])

    def test_reforge_into_same_dir_keeps_sums_verifiable(self):
        # Regression: a second forge into the same dir used to collect
        # the previous run's SHA256SUMS.txt as an artifact, then record
        # a hash the new write immediately invalidated — `sha256sum -c`
        # failed on the re-forged pack and the artifact path list
        # differed between runs.
        # NOTE: the re-forge uses its own app slug ("W1Reforge"): the
        # ZIP lives in out_dir.parent, so two forges with the same slug
        # and sibling output roots share one ZIP path — the second forge
        # would rewrite the first run's ZIP (pre-existing layout, not
        # W1's) and stale the class fixture's recorded zip_sha256.
        tmp = Path(tempfile.mkdtemp(prefix="w1-reforge-", dir=ROOT / "generated_bundles"))
        zip_path = None
        try:
            kwargs = dict(
                brief=BRIEF,
                app_name="W1Reforge",
                package_id="com.w1.reforge",
                backend="procedural",
                seed=11,
                output_root=str(tmp),
                include_artifacts=True,
            )
            first = forge_full_package(**kwargs)
            first_paths = [e["path"] for e in first["artifacts"]]
            second = forge_full_package(**kwargs)
            zip_path = Path(second["zip_path"])
            second_paths = [e["path"] for e in second["artifacts"]]
            self.assertEqual(first_paths, second_paths)
            self.assertNotIn("SHA256SUMS.txt", second_paths)
            out_dir = Path(second["output_dir"])
            if shutil.which("sha256sum") is None:
                self.skipTest("sha256sum not installed")
            proc = subprocess.run(
                ["sha256sum", "-c", "SHA256SUMS.txt"],
                cwd=out_dir,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        finally:
            # The ZIP lives in out_dir.parent (generated_bundles/), not
            # inside tmp, so remove it explicitly alongside the scratch dir.
            if zip_path is not None:
                zip_path.unlink(missing_ok=True)
            shutil.rmtree(tmp, ignore_errors=True)

    def test_summary_response_carries_release_fields(self):
        # The default (summary) MCP response keeps the release fields —
        # only the artifacts array is withheld.
        for key in ("version", "git_sha", "license", "sha256sums_path", "version_txt_path"):
            self.assertIn(key, self.result)
        self.assertNotIn("artifacts", self.result)
        self.assertEqual(self.result["license"], "MIT AND CC0-1.0")


if __name__ == "__main__":
    unittest.main()
