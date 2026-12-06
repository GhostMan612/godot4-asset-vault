"""Response-size discipline for forge_full_package (R24, m4 + Track 12
amendment: Pack 6 pagination shape).

Default MCP response is a summary (counts, zip_path, zip_sha256,
output_dir, manifest_path) under 16 KB; the full manifest is still
written to forge_manifest.json on disk, unchanged in shape. Opt-in
``include_artifacts: true`` restores the artifact array, paginated:
at most 50 rows per page with ``total_matches`` and a ``next_offset``
cursor (``artifact_offset`` selects the page).

Forge runs use the procedural backend (offline, deterministic seed);
each integration forge takes ~15 s on this VM. The output root must
live inside the repo (path sandbox), so forges go to a scratch dir
under generated_bundles/ (git-ignored) and are removed afterwards.
"""

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import audio_studio_tools as tools  # noqa: E402
from studio_service.forge_pipeline import (  # noqa: E402
    FORGE_ARTIFACT_PAGE_SIZE,
    FORGE_SUMMARY_MAX_BYTES,
    _paginate_artifacts,
    forge_full_package,
)

BRIEF = "R24 summary-response pack: tactical sci-fi UI"
APP = "R24Pack"
PACKAGE_ID = "com.r24.pack"

# Disk-manifest key set: the exact shape forge_full_package wrote before
# R24 (no pagination fields, no manifest_path — those live only in the
# returned response). W1 adds version / git_sha / license (W1a) plus the
# sha256sums_path / version_txt_path release-artifact paths.
EXPECTED_DISK_KEYS = {
    "app_name",
    "artifact_count",
    "artifacts",
    "audio_bgm_count",
    "audio_engines",
    "audio_sfx_count",
    "backgrounds",
    "brief",
    "forge",
    "generated_at",
    "genre",
    "git_sha",
    "license",
    "output_dir",
    "package_id",
    "palette",
    "plan_source",
    "play_store",
    "seed",
    "sha256sums_path",
    "splash",
    "sprite_count",
    "sprites",
    "status",
    "ui_count",
    "version",
    "version_txt_path",
    "zip_path",
    "zip_sha256",
    "zip_size_mb",
}


def _forge_kwargs(output_root, **overrides):
    kwargs = {
        "brief": BRIEF,
        "app_name": APP,
        "package_id": PACKAGE_ID,
        "backend": "procedural",
        "seed": 11,
        "output_root": output_root,
    }
    kwargs.update(overrides)
    return kwargs


def _read_disk_manifest(result: dict) -> dict:
    manifest_path = Path(result["output_dir"]) / "forge_manifest.json"
    assert manifest_path.is_file(), f"manifest missing on disk: {manifest_path}"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _verify_artifact_hashes(out_dir: Path, artifacts: list) -> None:
    """Every non-self entry's recorded hash must match the file on disk."""
    for entry in artifacts:
        if entry.get("self") is True:
            assert "sha256" not in entry and "bytes" not in entry, entry
            continue
        fp = out_dir / entry["path"]
        assert fp.is_file(), entry["path"]
        assert entry["sha256"] == hashlib.sha256(fp.read_bytes()).hexdigest(), entry["path"]
        assert entry["bytes"] == fp.stat().st_size, entry["path"]


class TestForgeSummaryResponse(unittest.TestCase):
    def test_default_response_is_summary_under_16kb(self):
        tmp = Path(tempfile.mkdtemp(prefix="r24-summary-", dir=ROOT / "generated_bundles"))
        try:
            result = tools.call_tool("forge_full_package", _forge_kwargs(str(tmp)))
            payload = json.dumps(result).encode("utf-8")
            self.assertLess(
                len(payload),
                FORGE_SUMMARY_MAX_BYTES,
                f"default response is {len(payload)} bytes, must be <16 KB",
            )
            # Summary shape: counts + zip + output dir, no artifact array.
            self.assertNotIn("artifacts", result)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["app_name"], APP)
            self.assertGreaterEqual(result["artifact_count"], 50)
            for key in ("zip_path", "zip_sha256", "output_dir", "manifest_path"):
                self.assertIn(key, result)
            self.assertTrue(Path(result["zip_path"]).is_file())
            self.assertEqual(
                result["manifest_path"],
                str(Path(result["output_dir"]) / "forge_manifest.json"),
            )
            # Fields run_self_test depends on stay in the summary.
            self.assertIn("play_store_compliance", result["play_store"])
            # Full manifest on disk, unchanged in shape.
            disk = _read_disk_manifest(result)
            self.assertEqual(set(disk.keys()), EXPECTED_DISK_KEYS)
            self.assertNotIn("total_matches", disk)
            self.assertNotIn("next_offset", disk)
            self.assertNotIn("manifest_path", disk)
            self.assertEqual(len(disk["artifacts"]), result["artifact_count"])
            self.assertEqual(disk["zip_sha256"], result["zip_sha256"])
            self.assertEqual(disk["zip_path"], result["zip_path"])
            _verify_artifact_hashes(Path(result["output_dir"]), disk["artifacts"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_include_artifacts_paginates_with_total_and_cursor(self):
        tmp = Path(tempfile.mkdtemp(prefix="r24-paged-", dir=ROOT / "generated_bundles"))
        try:
            page1 = tools.call_tool(
                "forge_full_package",
                _forge_kwargs(str(tmp), include_artifacts=True, artifact_offset=0),
            )
            disk1 = _read_disk_manifest(page1)
            total = len(disk1["artifacts"])
            self.assertGreater(total, FORGE_ARTIFACT_PAGE_SIZE, "pack needs >50 artifacts to page")
            self.assertEqual(page1["total_matches"], total)
            self.assertEqual(page1["artifact_count"], total)
            self.assertEqual(page1["artifact_offset"], 0)
            self.assertEqual(page1["artifact_page_size"], FORGE_ARTIFACT_PAGE_SIZE)
            self.assertEqual(len(page1["artifacts"]), FORGE_ARTIFACT_PAGE_SIZE)
            self.assertEqual(page1["next_offset"], FORGE_ARTIFACT_PAGE_SIZE)
            self.assertEqual(page1["artifacts"], disk1["artifacts"][:FORGE_ARTIFACT_PAGE_SIZE])
            # Page 2 through the real function, via the returned cursor.
            page2 = forge_full_package(
                **_forge_kwargs(
                    str(tmp),
                    include_artifacts=True,
                    artifact_offset=page1["next_offset"],
                )
            )
            disk2 = _read_disk_manifest(page2)
            self.assertEqual(page2["total_matches"], len(disk2["artifacts"]))
            self.assertEqual(page2["artifact_offset"], FORGE_ARTIFACT_PAGE_SIZE)
            self.assertEqual(
                page2["artifacts"], disk2["artifacts"][FORGE_ARTIFACT_PAGE_SIZE:]
            )
            self.assertLessEqual(len(page2["artifacts"]), FORGE_ARTIFACT_PAGE_SIZE)
            self.assertIsNone(page2["next_offset"], "last page must carry a null cursor")
            # Walking both pages reconstructs the full on-disk array.
            # (Compare paths only: a re-forge is not byte-identical —
            # timestamps inside generated files change hashes — but the
            # plan, and therefore the path list, is deterministic.)
            self.assertEqual(
                [a["path"] for a in page1["artifacts"] + page2["artifacts"]],
                [a["path"] for a in disk2["artifacts"]],
            )
            self.assertEqual(page1["total_matches"], page2["total_matches"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestPaginateArtifacts(unittest.TestCase):
    def _rows(self, n):
        return [{"path": f"a/{i:03d}.png", "bytes": i, "sha256": f"{i:064x}"} for i in range(n)]

    def test_pages_of_50_with_cursor(self):
        rows = self._rows(123)
        page, total, nxt = _paginate_artifacts(rows, 0)
        self.assertEqual((len(page), total, nxt), (50, 123, 50))
        self.assertEqual(page, rows[:50])
        page, total, nxt = _paginate_artifacts(rows, 50)
        self.assertEqual((len(page), total, nxt), (50, 123, 100))
        page, total, nxt = _paginate_artifacts(rows, 100)
        self.assertEqual((len(page), total, nxt), (23, 123, None))
        self.assertEqual(page, rows[100:])

    def test_exact_multiple_has_no_trailing_page(self):
        rows = self._rows(100)
        _, _, nxt = _paginate_artifacts(rows, 50)
        self.assertIsNone(nxt)

    def test_offset_past_end_is_empty_with_null_cursor(self):
        rows = self._rows(10)
        page, total, nxt = _paginate_artifacts(rows, 200)
        self.assertEqual((page, total, nxt), ([], 10, None))

    def test_negative_offset_clamps_to_zero(self):
        rows = self._rows(60)
        page, total, nxt = _paginate_artifacts(rows, -5)
        self.assertEqual((len(page), total, nxt), (50, 60, 50))
        self.assertEqual(page, rows[:50])


class TestForgeFullPackageSchema(unittest.TestCase):
    def test_schema_declares_opt_in_and_cursor(self):
        props = tools.TOOLS["forge_full_package"]["input_schema"]["properties"]
        self.assertEqual(props["include_artifacts"]["type"], "boolean")
        self.assertEqual(props["artifact_offset"]["type"], "integer")
        # Description untouched: the R23 golden eval pins its keywords.
        desc = tools.TOOLS["forge_full_package"]["description"]
        self.assertIn("ZIP and SHA-256 manifest", desc)


if __name__ == "__main__":
    unittest.main()
