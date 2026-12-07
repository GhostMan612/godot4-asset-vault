"""Q2: forge ZIP pack/unpack round-trip test (highest ROI — the B4 class).

Acceptance (from the Track 8 QA plan):
- run ``forge_full_package`` on a fixed brief with the procedural
  backend; unzip the produced ZIP;
- assert every manifest entry exists with matching bytes and SHA-256;
- re-pack and assert stability;
- include the sprite ``pack_manifest.json`` round-trip — two packs in
  one run must not overwrite each other's manifest (B4: sharing one
  ``sprites/`` output dir made every sprite write the same
  ``pack_manifest.json``, so only the last survived).

Layout facts the assertions depend on (all pinned by the forge code,
not assumed here):
- the ZIP is built *before* ``_collect_artifacts`` rewrites
  ``forge_manifest.json`` with the artifacts array, so the ZIP carries
  the pre-artifacts draft of the manifest — byte-compare skips it and
  instead checks the draft parses and agrees with the on-disk manifest
  on every field except the artifact/ZIP fields;
- ``SHA256SUMS.txt`` is written *after* the ZIP is built (W1), so it
  is absent from the ZIP by design;
- every other artifact entry carries a ``sha256`` that must verify
  against both the file on disk and the bytes inside the ZIP.

One procedural forge run is shared by the class (~15-30 s on this VM).
The output root must live inside the repo (path sandbox), so the forge
goes to a scratch dir under ``generated_bundles/`` (git-ignored) and is
removed afterwards — same pattern as the W1 release-artifacts tests.
"""

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.forge_pipeline import (  # noqa: E402
    ZIP_STORED_SUFFIXES,
    forge_full_package,
)
from studio_service.image_forge import sha256_of, slugify  # noqa: E402

BRIEF = "Q2 round-trip pack: tactical sci-fi UI"
APP = "Q2Pack"
PACKAGE_ID = "com.q2.pack"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestForgeZipRoundTrip(unittest.TestCase):
    """One procedural forge run; the ZIP must unpack byte-identical."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="q2-roundtrip-", dir=ROOT / "generated_bundles"))
        cls.result = forge_full_package(
            BRIEF,
            app_name=APP,
            package_id=PACKAGE_ID,
            backend="procedural",
            seed=42,
            output_root=str(cls.tmp),
        )
        cls.out_dir = Path(cls.result["output_dir"])
        cls.zip_path = Path(cls.result["zip_path"])
        cls.manifest = json.loads((cls.out_dir / "forge_manifest.json").read_text(encoding="utf-8"))
        # ZIP arcnames are rooted at the app slug (forge_pipeline.py
        # builds them as Path(slug) / rel), not at the output dir name:
        # output_root is used as-is, so out_dir is the mkdtemp dir.
        cls.slug = slugify(APP)
        with zipfile.ZipFile(cls.zip_path) as zf:
            cls.zip_bytes = {info.filename: zf.read(info.filename) for info in zf.infolist()}
        cls.zip_names = sorted(cls.zip_bytes)

    @classmethod
    def tearDownClass(cls):
        # The ZIP lives in out_dir.parent (generated_bundles/), not
        # inside tmp, so remove it explicitly alongside the scratch dir.
        cls.zip_path.unlink(missing_ok=True)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_zip_is_valid_and_manifest_records_its_hash(self):
        self.assertTrue(self.zip_path.is_file(), "forge ZIP missing")
        with zipfile.ZipFile(self.zip_path) as zf:
            self.assertIsNone(zf.testzip(), "ZIP has a corrupt entry")
        self.assertEqual(self.manifest["status"], "ok")
        self.assertEqual(self.manifest["brief"], BRIEF)
        self.assertEqual(self.manifest["zip_path"], str(self.zip_path))
        self.assertEqual(self.manifest["zip_sha256"], sha256_of(self.zip_path))
        self.assertGreater(self.zip_path.stat().st_size, 0)
        # The manifest itself ships in the ZIP (as its pre-artifacts
        # draft — see module docstring), so the pack is self-describing.
        self.assertIn(f"{self.slug}/forge_manifest.json", self.zip_names)

    def test_every_manifest_artifact_exists_in_zip_with_matching_hash(self):
        hashed = [e for e in self.manifest["artifacts"] if "sha256" in e]
        self.assertGreater(len(hashed), 0, "manifest has no hashed artifacts")
        for entry in hashed:
            arcname = f"{self.slug}/{entry['path']}"
            self.assertIn(arcname, self.zip_bytes, f"manifest entry missing from ZIP: {entry['path']}")
            zip_digest = _sha256_bytes(self.zip_bytes[arcname])
            self.assertEqual(zip_digest, entry["sha256"], f"ZIP bytes differ from manifest hash: {entry['path']}")
            disk_digest = sha256_of(self.out_dir / entry["path"])
            self.assertEqual(disk_digest, entry["sha256"], f"disk bytes differ from manifest hash: {entry['path']}")
            self.assertEqual(
                len(self.zip_bytes[arcname]),
                entry["bytes"],
                f"ZIP byte count differs from manifest: {entry['path']}",
            )
        # The manifest's self entry (no hash) is the only artifact
        # without a sha256 — nothing else may skip hash verification.
        self_entries = [e for e in self.manifest["artifacts"] if e.get("self") is True]
        self.assertEqual([e["path"] for e in self_entries], ["forge_manifest.json"])
        self.assertEqual(len(hashed) + len(self_entries), len(self.manifest["artifacts"]))

    def test_extracted_tree_matches_on_disk_byte_for_byte(self):
        # Every file in the ZIP unpacks byte-identical to the file on
        # disk, except forge_manifest.json (ZIP carries the pre-artifacts
        # draft) and SHA256SUMS.txt (written after the ZIP build, so it
        # is absent from the ZIP by design — W1).
        with tempfile.TemporaryDirectory(prefix="q2-extract-") as tmp:
            extract_dir = Path(tmp)
            with zipfile.ZipFile(self.zip_path) as zf:
                zf.extractall(extract_dir)
            extracted_root = extract_dir / self.slug
            self.assertTrue(extracted_root.is_dir(), "ZIP root dir missing after extract")
            extracted = {
                p.relative_to(extracted_root).as_posix(): p
                for p in extracted_root.rglob("*")
                if p.is_file()
            }
            on_disk = {
                p.relative_to(self.out_dir).as_posix(): p
                for p in self.out_dir.rglob("*")
                if p.is_file()
            }
            self.assertEqual(
                sorted(extracted),
                sorted(p for p in on_disk if p != "SHA256SUMS.txt"),
                "ZIP file set differs from the forge output dir",
            )
            self.assertNotIn("SHA256SUMS.txt", extracted)
            for rel, extracted_path in extracted.items():
                if rel == "forge_manifest.json":
                    continue
                self.assertEqual(
                    extracted_path.read_bytes(),
                    on_disk[rel].read_bytes(),
                    f"unpacked bytes differ from disk: {rel}",
                )
            # The ZIP's manifest draft parses and agrees with the
            # on-disk manifest on every field except the ones added
            # after the ZIP was built (artifacts + ZIP fields).
            zip_manifest = json.loads(extracted["forge_manifest.json"].read_text(encoding="utf-8"))
            self.assertEqual(zip_manifest["status"], "ok")
            self.assertEqual(zip_manifest["brief"], BRIEF)
            added_after_zip = {
                "artifacts",
                "artifact_count",
                "zip_path",
                "zip_sha256",
                "zip_size_mb",
                "sha256sums_path",
                "version_txt_path",
            }
            for key, value in zip_manifest.items():
                if key in added_after_zip:
                    continue
                self.assertEqual(value, self.manifest[key], f"ZIP manifest draft differs on {key!r}")
            for key in added_after_zip:
                self.assertIn(key, self.manifest)

    def test_sprite_pack_manifests_survive_distinct_per_pack(self):
        # B4 class: each sprite pack writes its own pack_manifest.json
        # under sprites/<slug>/ — two packs in one run must not
        # overwrite each other's manifest. A reintroduced B4 (all
        # sprites sharing one output dir) collapses these to a single
        # path whose manifest names only the last sprite.
        sprites = self.manifest["sprites"]
        self.assertGreaterEqual(len(sprites), 2, "need at least two sprite packs to test B4")
        self.assertEqual(len(sprites), self.manifest["sprite_count"])
        sprite_names = [s["name"] for s in sprites]
        self.assertEqual(len(set(sprite_names)), len(sprite_names), "sprite names must be distinct")
        manifests = {}
        seen_files: set[str] = set()
        for name in sprite_names:
            arcname = f"{self.slug}/sprites/{name}/pack_manifest.json"
            self.assertIn(arcname, self.zip_bytes, f"missing sprite manifest in ZIP: {arcname}")
            pack = json.loads(self.zip_bytes[arcname].decode("utf-8"))
            self.assertEqual(pack["name"], name, f"manifest at {arcname} names the wrong sprite")
            self.assertEqual(pack["status"], "ok")
            self.assertEqual(pack["file_count"], len(pack["files"]))
            # Every file the manifest lists must hash-verify against
            # the bytes actually inside the ZIP (self entry excluded).
            for fentry in pack["files"]:
                if fentry.get("self") is True:
                    self.assertEqual(fentry["path"], "pack_manifest.json")
                    continue
                file_arc = f"{self.slug}/sprites/{name}/{fentry['path']}"
                self.assertIn(file_arc, self.zip_bytes, f"manifest-listed file missing from ZIP: {file_arc}")
                self.assertEqual(
                    _sha256_bytes(self.zip_bytes[file_arc]),
                    fentry["sha256"],
                    f"hash mismatch for {file_arc}",
                )
                self.assertNotIn(
                    fentry["path"],
                    seen_files,
                    f"file path {fentry['path']!r} listed by two sprite manifests — B4 overwrite",
                )
                seen_files.add(fentry["path"])
            manifests[name] = pack
        # The manifests must be genuinely per-pack: distinct names and
        # distinct content (identical bytes would mean one manifest
        # overwrote the other).
        self.assertEqual(set(manifests), set(sprite_names))
        raw = {name: self.zip_bytes[f"{self.slug}/sprites/{name}/pack_manifest.json"] for name in sprite_names}
        self.assertEqual(len(set(raw.values())), len(sprite_names), "sprite manifests are byte-identical — overwrite")

    def test_all_pack_manifests_in_zip_parse(self):
        # Every pack_manifest.json the forge writes (sprites, audio,
        # backgrounds, splash, UI) must survive the round-trip as
        # parseable JSON — not just the sprite ones.
        pack_manifests = [n for n in self.zip_names if n.endswith("/pack_manifest.json")]
        self.assertGreaterEqual(len(pack_manifests), len(self.manifest["sprites"]) + 1)
        for arcname in pack_manifests:
            try:
                parsed = json.loads(self.zip_bytes[arcname].decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                self.fail(f"pack manifest does not parse after round-trip: {arcname}: {exc}")
            self.assertEqual(parsed.get("status"), "ok", arcname)

    def test_repack_is_stable(self):
        # Re-pack: extract the ZIP, build a fresh ZIP from the extracted
        # tree with the same arcname layout and the same STORED/DEFLATED
        # rule (R11), and assert the re-packed ZIP carries the same
        # entries with byte-identical contents. (Whole-file ZIP bytes
        # are not compared — ZIP headers embed timestamps.)
        with tempfile.TemporaryDirectory(prefix="q2-repack-") as tmp:
            extract_dir = Path(tmp) / "extracted"
            repacked_path = Path(tmp) / "repacked.zip"
            with zipfile.ZipFile(self.zip_path) as zf:
                zf.extractall(extract_dir)
            extracted_root = extract_dir / self.slug
            with zipfile.ZipFile(repacked_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                for fp in sorted(extracted_root.rglob("*")):
                    if not fp.is_file():
                        continue
                    arcname = (Path(self.slug) / fp.relative_to(extracted_root)).as_posix()
                    if fp.suffix.lower() in ZIP_STORED_SUFFIXES:
                        zf.write(fp, arcname, compress_type=zipfile.ZIP_STORED)
                    else:
                        zf.write(fp, arcname)
            with zipfile.ZipFile(repacked_path) as zf:
                repacked = {info.filename: zf.read(info.filename) for info in zf.infolist()}
            self.assertEqual(sorted(repacked), self.zip_names, "re-packed ZIP entry set differs")
            for arcname, data in repacked.items():
                self.assertEqual(data, self.zip_bytes[arcname], f"re-packed bytes differ: {arcname}")


if __name__ == "__main__":
    unittest.main()
