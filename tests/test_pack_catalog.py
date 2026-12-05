"""Tests for P39 (M39): one catalog lists every pack, and a consumer
can name pack+version and get a verified artifact.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from tools.build_pack_catalog import (
    INITIAL_VERSION,
    build_catalog,
    load_catalog,
    pack_digest,
    verify_pack,
)

EXPECTED_PACKS = {
    "tacplanshooter",
    "tacplanshooter_hd",
    "sovereign_nodes_hd",
    "pathfinder_god_hd",
    "themes",
    "vendor",
}


class TestPackCatalog(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()

    def test_catalog_lists_all_six_packs(self):
        self.assertEqual({p["name"] for p in self.catalog["packs"]}, EXPECTED_PACKS)
        self.assertEqual(self.catalog["catalog_version"], 1)

    def test_every_entry_has_version_hash_provenance_regen(self):
        for pack in self.catalog["packs"]:
            for key in ("name", "version", "path", "description", "files",
                        "bytes", "sha256", "provenance", "provenance_ref",
                        "regenerate", "regenerate_notes"):
                self.assertIn(key, pack, pack["name"])
            self.assertEqual(pack["version"], INITIAL_VERSION)
            self.assertEqual(len(pack["sha256"]), 64)
            self.assertGreater(pack["files"], 0)
            self.assertGreater(pack["bytes"], 0)
            self.assertTrue(pack["regenerate"], pack["name"])

    def test_every_pack_dir_exists_and_matches(self):
        for pack in self.catalog["packs"]:
            pack_dir = ROOT / pack["path"]
            self.assertTrue(pack_dir.is_dir(), pack["path"])
            sha256, files, total_bytes = pack_digest(pack_dir)
            self.assertEqual(sha256, pack["sha256"], pack["name"])
            self.assertEqual(files, pack["files"], pack["name"])
            self.assertEqual(total_bytes, pack["bytes"], pack["name"])

    def test_regenerate_commands_name_real_scripts(self):
        for pack in self.catalog["packs"]:
            for cmd in pack["regenerate"]:
                script = cmd.split()[1]
                self.assertTrue((ROOT / script).is_file(), f"{pack['name']}: {cmd}")

    def test_verify_pack_accepts_correct_version(self):
        for pack in self.catalog["packs"]:
            ok, msg = verify_pack(self.catalog, pack["name"], pack["version"])
            self.assertTrue(ok, msg)

    def test_verify_pack_rejects_wrong_version(self):
        ok, msg = verify_pack(self.catalog, "themes", "9.9.9")
        self.assertFalse(ok)
        self.assertIn("9.9.9", msg)

    def test_verify_pack_rejects_unknown_pack(self):
        ok, msg = verify_pack(self.catalog, "nope", "1.0.0")
        self.assertFalse(ok)
        self.assertIn("unknown pack", msg)

    def test_verify_pack_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = ROOT / "themes"
            copy = tmp / "themes"
            shutil.copytree(src, copy)
            # Flip one byte in a copy; the catalog digest must no longer match.
            target = next(copy.rglob("*.png"))
            data = bytearray(target.read_bytes())
            data[0] ^= 0xFF
            target.write_bytes(bytes(data))
            ok, msg = verify_pack(self.catalog, "themes", "1.0.0", root=tmp)
            self.assertFalse(ok)
            self.assertIn("digest mismatch", msg)
            # And a digest recomputed over the tampered tree differs
            # from the committed one.
            tampered_sha, _, _ = pack_digest(copy)
            committed = next(p for p in self.catalog["packs"] if p["name"] == "themes")
            self.assertNotEqual(tampered_sha, committed["sha256"])

    def test_catalog_is_deterministic(self):
        again = build_catalog()
        self.assertEqual(again, self.catalog)

    def test_readme_has_a_section_per_pack(self):
        readme = (ROOT / "README.md").read_text()
        self.assertIn("## Packs", readme)
        for name in EXPECTED_PACKS:
            self.assertIn(f"### `{name}`", readme, name)
        self.assertIn("packs.json", readme)

    def test_docs_page_exists(self):
        docs = (ROOT / "docs" / "PACKS.md").read_text()
        self.assertIn("build_pack_catalog.py --pack", docs)
        self.assertIn("Versioning policy", docs)


if __name__ == "__main__":
    unittest.main()
