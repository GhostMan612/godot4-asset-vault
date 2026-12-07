"""Q4 — golden values live in tests/golden/, not in test literals.

Guards for the golden-file layout itself:

* ``tests/golden/shared_image_helpers.json`` has the schema
  ``tests/test_shared_image_helpers.py`` loads, the documented
  theme-normal-map drift note is attached to the golden it covers, and
  no ``vault-wt`` / ``p43-goldens`` worktree reference survives
  anywhere under ``tests/golden/`` or in the helper test file.
* ``tests/golden/asset_budgets/`` (PF1 fixtures, Q4 amendment) matches
  its manifest: dimensions, sidecar VRAM mode, BGM duration/size, and
  distinct expected codes per failing fixture. The BGM fixture is also
  content-clean under the R27 verifier checks, so it trips only the
  PF1 budget warn, never the content QA.
* ``tools/regen_goldens.py --check`` passes, i.e. the checked-in
  goldens are exactly what current code reproduces from a clean
  checkout with no worktree present.

Stdlib unittest only — no pytest dependency.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import verify_assets  # noqa: E402

GOLDEN_DIR = ROOT / "tests" / "golden"
SHARED_GOLDEN_PATH = GOLDEN_DIR / "shared_image_helpers.json"
BUDGET_DIR = GOLDEN_DIR / "asset_budgets"
BUDGET_MANIFEST_PATH = BUDGET_DIR / "manifest.json"


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class TestSharedImageGoldenSchema(unittest.TestCase):
    def test_golden_file_has_every_key_the_helper_tests_load(self):
        golden = _load_json(SHARED_GOLDEN_PATH)
        self.assertEqual(
            sorted(golden["slug"]), ["apk", "audio", "cases", "forge"]
        )
        self.assertEqual(len(golden["slug"]["cases"]), 7)
        for key in ("forge", "apk", "audio"):
            self.assertEqual(len(golden["slug"][key]), 7)
        self.assertEqual(len(golden["chroma_pixels"]), 16)
        self.assertEqual(len(golden["theme_normal_pixels"]), 36)
        self.assertEqual(sorted(golden["sobel"]), ["8dir_png", "defect_png"])
        for key in ("defect_png", "8dir_png"):
            self.assertEqual(len(golden["sobel"][key]), 2)
            for sha in golden["sobel"][key]:
                self.assertRegex(sha, r"^[0-9a-f]{16}$")
        self.assertRegex(golden["wav"]["raw_sha"], r"^[0-9a-f]{16}$")
        self.assertRegex(golden["wav"]["lufs_sha"], r"^[0-9a-f]{16}$")
        self.assertIn("SpriteFrames", golden["bootstrap_tres"])
        self.assertRegex(golden["defect_tres_sha"], r"^[0-9a-f]{64}$")

    def test_theme_normal_map_drift_note_stays_attached_to_its_golden(self):
        golden = _load_json(SHARED_GOLDEN_PATH)
        note = golden["notes"]["theme_normal_map"]
        self.assertIn("strength 1.6", note)
        self.assertIn("strength-2", note)
        self.assertIn("intentional", note.lower())
        self.assertIn("T1 (Dec 2026)", golden["notes"]["wav"])

    def test_no_worktree_reference_survives(self):
        checked = [SHARED_GOLDEN_PATH, BUDGET_MANIFEST_PATH]
        checked += sorted(BUDGET_DIR.glob("*.import"))
        checked.append(ROOT / "tests" / "test_shared_image_helpers.py")
        checked.append(ROOT / "tools" / "regen_goldens.py")
        for path in checked:
            text = path.read_text(encoding="utf-8", errors="ignore")
            self.assertNotIn("vault-wt", text, str(path))
            self.assertNotIn("p43-goldens", text, str(path))


class TestAssetBudgetFixtures(unittest.TestCase):
    def test_manifest_covers_all_four_fixtures_with_distinct_codes(self):
        manifest = _load_json(BUDGET_MANIFEST_PATH)
        self.assertEqual(manifest["design_thresholds"]["texture_max_dimension_px"], 2048)
        fixtures = manifest["fixtures"]
        self.assertEqual(len(fixtures), 4)
        self.assertEqual(len({f["id"] for f in fixtures}), 4)
        codes = [f["expected_code"] for f in fixtures if f["expected_code"] is not None]
        self.assertEqual(len(codes), 3)
        self.assertEqual(len(set(codes)), 3)
        self.assertEqual(
            {f["id"] for f in fixtures if f["expected_code"] is None},
            {"within-budget-texture"},
        )

    def test_texture_fixtures_match_manifest_dimensions_and_sidecars(self):
        manifest = _load_json(BUDGET_MANIFEST_PATH)
        for fixture in manifest["fixtures"]:
            if fixture["kind"] != "texture":
                continue
            png_path = BUDGET_DIR / fixture["file"]
            with Image.open(png_path) as im:
                self.assertEqual(
                    im.size,
                    (fixture["width_px"], fixture["height_px"]),
                    fixture["id"],
                )
            sidecar = (BUDGET_DIR / fixture["sidecar"]).read_text(encoding="utf-8")
            self.assertIn(f"compress/mode={fixture['compress_mode']}", sidecar)
            vram = "true" if fixture["vram_texture"] else "false"
            self.assertIn(f'"vram_texture": {vram}', sidecar)

    def test_over_budget_texture_is_over_and_violation_is_within_budget(self):
        manifest = _load_json(BUDGET_MANIFEST_PATH)
        by_id = {f["id"]: f for f in manifest["fixtures"]}
        limit = manifest["design_thresholds"]["texture_max_dimension_px"]
        over = by_id["over-budget-texture"]
        self.assertGreater(max(over["width_px"], over["height_px"]), limit)
        self.assertEqual(over["compress_mode"], 2)  # fails on size alone
        violation = by_id["vram-mode-violation"]
        self.assertLessEqual(max(violation["width_px"], violation["height_px"]), limit)
        self.assertEqual(violation["compress_mode"], 0)  # fails on mode alone
        control = by_id["within-budget-texture"]
        self.assertLessEqual(max(control["width_px"], control["height_px"]), limit)
        self.assertEqual(control["compress_mode"], 2)

    def test_bgm_fixture_is_over_both_design_thresholds(self):
        manifest = _load_json(BUDGET_MANIFEST_PATH)
        by_id = {f["id"]: f for f in manifest["fixtures"]}
        bgm = by_id["over-threshold-bgm"]
        wav_path = BUDGET_DIR / bgm["file"]
        with wave.open(str(wav_path), "rb") as wf:
            self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()), (1, 2, 44100))
            duration = wf.getnframes() / wf.getframerate()
        self.assertAlmostEqual(duration, bgm["duration_s"], places=1)
        self.assertGreater(duration, manifest["design_thresholds"]["bgm_warn_duration_s"])
        size_mib = wav_path.stat().st_size / (1024 * 1024)
        self.assertGreater(size_mib, manifest["design_thresholds"]["bgm_warn_size_mib"])

    def test_bgm_fixture_is_content_clean_under_the_r27_verifier(self):
        # The BGM must trip only PF1's budget warn, never the R27
        # content QA (silence / clipping / DC / LUFS) — so verify it
        # against the real verifier on an isolated root.
        manifest = _load_json(BUDGET_MANIFEST_PATH)
        bgm = next(f for f in manifest["fixtures"] if f["id"] == "over-threshold-bgm")
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            audio = root / "audio"
            audio.mkdir()
            shutil.copy2(BUDGET_DIR / bgm["file"], audio / bgm["file"])
            v = verify_assets.Verifier(root)
            v.check_wavs()
            self.assertEqual(v.findings, [], f"verifier findings: {v.findings}")


class TestRegenCheck(unittest.TestCase):
    def test_regen_check_passes(self):
        # The checked-in goldens are exactly what current code
        # reproduces — the "reproducible from a clean checkout"
        # acceptance, enforced on every suite run.
        proc = subprocess.run(
            [sys.executable, "tools/regen_goldens.py", "--check"],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            timeout=300,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("goldens are up to date", proc.stdout)


if __name__ == "__main__":
    unittest.main()
