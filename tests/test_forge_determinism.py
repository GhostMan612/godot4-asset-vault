"""Q5: forge-output determinism test (two processes, fixed seed, byte compare).

Acceptance (from the Track 8 QA plan):
- run the procedural forge twice in separate processes with the same
  brief and fixed seed; byte-compare the PNG and WAV outputs (not just
  the seed — ``test_seed_determinism.py`` already covers the seed);
- WAV outputs byte-identical; PNG outputs byte-identical on the
  procedural forge path, or the diff is diagnosed to a named unseeded
  source and fixed in-PR;
- the test becomes the regression test for the open "bootstrap PNG
  non-determinism" item at the forge layer.

Localization (measured 6 Dec 2026 with a scratch probe before this
test was written — two ``forge_full_package`` runs, seed 42, same
brief, separate processes, 78 files each):
- all 54 PNG/WAV asset files were byte-identical;
- exactly 10 files differed, all in the timestamped/path-bearing
  layer, none of them assets:
  ``forge_manifest.json`` (``generated_at`` wall-clock + absolute
  ``output_dir`` / ``zip_path`` / ``sha256sums_path`` /
  ``version_txt_path`` / ``play_store.zip_path`` + ``zip_sha256``),
  every ``pack_manifest.json`` (absolute ``output_dir`` / record
  paths), ``SHA256SUMS.txt`` (hashes of the above), and the Android
  Play Store bundle ZIP (ZIP entries embed file mtimes). The R23
  "re-forge with the same seed is not byte-identical" observation is
  therefore a manifest/ZIP-layer property, not an asset-layer leak:
  no production fix was needed for the PNG/WAV acceptance, and none
  is made here. ``test_only_timestamped_manifest_and_zip_files_differ``
  pins that localization — if a future leak moves into an asset file,
  it fails.

The output root must live inside the repo (path sandbox), so each run
goes to a scratch dir under ``generated_bundles/`` (git-ignored) and
is removed afterwards — same pattern as the Q2 round-trip tests. The
top-level forge ZIP lands in ``generated_bundles/`` next to the
scratch dirs (one path per app name, overwritten by each run) and is
removed with them. Three forge runs are shared by the class (~45-60 s
on this VM): two same-seed runs for the byte compare, one
different-seed run as a sensitivity control.
"""

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.image_forge import slugify  # noqa: E402

BRIEF = "Q5 determinism pack: tactical sci-fi UI"
APP = "Q5Determinism"
PACKAGE_ID = "com.q5.determinism"
SEED = 42
OTHER_SEED = 43

# One forge run per subprocess: the driver prints the output dir and
# ZIP path as JSON on its last stdout line; the test process walks the
# tree and hashes it. (The forge itself takes ~15-25 s per run, so the
# per-process timeout is generous.)
_DRIVER = (
    "import json, sys; sys.path.insert(0, {root!r}); "
    "from studio_service.forge_pipeline import forge_full_package; "
    "res = forge_full_package({brief!r}, app_name={app!r}, package_id={pkg!r}, "
    "backend='procedural', seed={seed}, output_root={out!r}); "
    "print(json.dumps({{'status': res['status'], 'output_dir': res['output_dir'], "
    "'zip_path': res['zip_path']}}))"
)

# Files whose bytes legitimately differ between two runs with the same
# seed — the timestamped / path-bearing layer (see module docstring).
# ``forge_manifest.json`` embeds generated_at + absolute output paths;
# every ``pack_manifest.json`` embeds absolute output paths; the ZIP
# entries embed file mtimes; SHA256SUMS.txt hashes the above.
TIMESTAMPED_SUFFIXES = ("forge_manifest.json", "pack_manifest.json", "SHA256SUMS.txt")
TIMESTAMPED_EXTENSIONS = (".zip",)


def _is_timestamped(rel: str) -> bool:
    return rel.endswith(TIMESTAMPED_SUFFIXES) or rel.endswith(TIMESTAMPED_EXTENSIONS)


def _run_one(out_dir: Path, seed: int) -> dict:
    code = _DRIVER.format(root=str(ROOT), brief=BRIEF, app=APP, pkg=PACKAGE_ID, seed=seed, out=str(out_dir))
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise AssertionError(f"forge subprocess (seed={seed}) failed:\n{proc.stdout}\n{proc.stderr}")
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    if result["status"] != "ok":
        raise AssertionError(f"forge subprocess (seed={seed}) returned status {result['status']!r}")
    return result


def _hash_tree(out_dir: Path) -> dict[str, str]:
    return {
        p.relative_to(out_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(out_dir.rglob("*"))
        if p.is_file()
    }


@unittest.skipUnless(
    importlib.util.find_spec("PIL") is not None and importlib.util.find_spec("numpy") is not None,
    "procedural forge needs Pillow + NumPy",
)
class TestForgeDeterminism(unittest.TestCase):
    """Two processes, fixed seed: PNG and WAV outputs must be byte-identical."""

    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp(prefix="q5-determinism-", dir=ROOT / "generated_bundles"))
        cls.run1 = _run_one(cls.base / "run1", SEED)
        cls.run2 = _run_one(cls.base / "run2", SEED)
        # Sensitivity control: a different seed must change the PNGs
        # (proves the byte compare below is not vacuous). WAVs are
        # brief-seeded, not forge-seeded, so the control asserts on PNGs
        # only — see test_different_seed_changes_png_bytes.
        cls.run_other_seed = _run_one(cls.base / "run-other-seed", OTHER_SEED)
        cls.out1 = Path(cls.run1["output_dir"])
        cls.out2 = Path(cls.run2["output_dir"])
        cls.out_other = Path(cls.run_other_seed["output_dir"])
        cls.files1 = _hash_tree(cls.out1)
        cls.files2 = _hash_tree(cls.out2)
        cls.files_other = _hash_tree(cls.out_other)
        cls.zips = {cls.run1["zip_path"], cls.run2["zip_path"], cls.run_other_seed["zip_path"]}

    @classmethod
    def tearDownClass(cls):
        for zip_path in cls.zips:
            Path(zip_path).unlink(missing_ok=True)
        shutil.rmtree(cls.base, ignore_errors=True)

    def test_runs_produced_distinct_output_dirs(self):
        self.assertNotEqual(str(self.out1), str(self.out2))
        self.assertTrue(self.out1.is_dir() and self.out2.is_dir())
        self.assertGreater(len(self.files1), 0, "first forge run produced no files")
        self.assertEqual(sorted(self.files1), sorted(self.files2), "forge file sets differ between runs")

    def test_png_and_wav_byte_identical_across_two_processes(self):
        # Q5 acceptance: same brief + fixed seed + separate processes ->
        # byte-identical PNG and WAV outputs.
        media1 = {r: h for r, h in self.files1.items() if r.endswith((".png", ".wav"))}
        media2 = {r: h for r, h in self.files2.items() if r.endswith((".png", ".wav"))}
        pngs = [r for r in media1 if r.endswith(".png")]
        wavs = [r for r in media1 if r.endswith(".wav")]
        self.assertGreater(len(pngs), 0, "no PNG outputs to compare — vacuous test")
        self.assertGreater(len(wavs), 0, "no WAV outputs to compare — vacuous test")
        self.assertEqual(sorted(media1), sorted(media2), "PNG/WAV file sets differ between runs")
        differing = [r for r in media1 if media1[r] != media2[r]]
        self.assertEqual(differing, [], f"PNG/WAV bytes differ between same-seed runs: {differing}")

    def test_only_timestamped_manifest_and_zip_files_differ(self):
        # Localization pin: the whole output tree is byte-identical
        # except the known timestamped/path-bearing layer. If an
        # unseeded source ever leaks into an asset file (.png, .wav,
        # .tres, .tscn, .gd, VERSION.txt, ...), this fails naming it.
        differing = [r for r in self.files1 if self.files1[r] != self.files2[r]]
        unexpected = [r for r in differing if not _is_timestamped(r)]
        self.assertEqual(
            unexpected,
            [],
            f"files outside the known timestamped layer differ between same-seed runs: {unexpected}",
        )

    def test_different_seed_changes_png_bytes(self):
        # Sensitivity control: the byte compare is not vacuous — a
        # different forge seed must change at least one PNG. (WAVs are
        # seeded from the brief, not the forge seed, so they are
        # expected to be identical here and are not asserted on.)
        pngs1 = {r: h for r, h in self.files1.items() if r.endswith(".png")}
        pngs_other = {r: h for r, h in self.files_other.items() if r.endswith(".png")}
        self.assertEqual(sorted(pngs1), sorted(pngs_other), "PNG file sets differ across seeds")
        changed = [r for r in pngs1 if pngs1[r] != pngs_other[r]]
        self.assertGreater(len(changed), 0, "different seed changed no PNG — byte compare may be vacuous")


if __name__ == "__main__":
    unittest.main()
