"""P09 manifest self-entry rule (M19): a manifest cannot hash itself.

The manifest's own entry is listed with "self": true and no sha256/bytes;
every other entry carries a sha256 that verifies against the file on disk.
Covers both the forge_manifest.json collector in forge_pipeline and the
pack_manifest.json writer in image_forge (procedural backend, offline).
"""

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio_service.forge_pipeline import _collect_artifacts  # noqa: E402


def _verify_entries(stage: Path, entries: list) -> None:
    """Every non-self entry's recorded hash must match the file on disk."""
    by_path = {e["path"]: e for e in entries}
    for rel, entry in by_path.items():
        if entry.get("self") is True:
            assert "sha256" not in entry and "bytes" not in entry, rel
            continue
        fp = stage / rel
        assert fp.is_file(), rel
        assert entry["sha256"] == hashlib.sha256(fp.read_bytes()).hexdigest(), rel
        if "bytes" in entry:  # forge_pipeline records bytes; image_forge does not
            assert entry["bytes"] == fp.stat().st_size, rel


class TestCollectArtifacts(unittest.TestCase):
    def test_self_entry_has_no_hash_and_others_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            (stage / "sprite.png").write_bytes(b"\x89PNG fake")
            (stage / "sub").mkdir()
            (stage / "sub" / "audio.wav").write_bytes(b"RIFF fake")
            (stage / "forge_manifest.json").write_text("{}\n", encoding="utf-8")

            entries = _collect_artifacts(stage)

            self_entry = [e for e in entries if e["path"] == "forge_manifest.json"]
            self.assertEqual(len(self_entry), 1)
            self.assertEqual(self_entry[0], {"path": "forge_manifest.json", "self": True})
            self.assertNotIn("sha256", self_entry[0])
            self.assertNotIn("bytes", self_entry[0])
            _verify_entries(stage, entries)
            self.assertEqual(len(entries), 3)

    def test_self_entry_stays_hashless_after_rewrite(self):
        # Writing the manifest changes the file being hashed, so a recorded
        # self-hash could never match disk. Re-collecting after the write
        # must still list the self entry with no hash and verify the rest.
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            (stage / "sprite.png").write_bytes(b"\x89PNG fake")
            entries = _collect_artifacts(stage)
            (stage / "forge_manifest.json").write_text(
                json.dumps({"files": entries}, indent=2) + "\n", encoding="utf-8"
            )
            re_collected = _collect_artifacts(stage)
            self.assertEqual(
                [e for e in re_collected if e["path"] == "forge_manifest.json"],
                [{"path": "forge_manifest.json", "self": True}],
            )
            _verify_entries(stage, re_collected)

    def test_custom_self_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            (stage / "pack_manifest.json").write_text("{}\n", encoding="utf-8")
            (stage / "a.txt").write_text("a", encoding="utf-8")
            entries = _collect_artifacts(stage, self_name="pack_manifest.json")
            self.assertIn({"path": "pack_manifest.json", "self": True}, entries)
            _verify_entries(stage, entries)


@unittest.skipUnless(
    importlib.util.find_spec("PIL") is not None and importlib.util.find_spec("numpy") is not None,
    "sprite package needs Pillow + NumPy",
)
class TestSpritePackManifest(unittest.TestCase):
    def test_pack_manifest_self_entry_and_hashes_verify(self):
        from studio_service.image_forge import forge_sprite_package

        # The P04 sandbox requires forge outputs to live under the vault
        # root, so the staging dir is created inside ROOT and removed by
        # the TemporaryDirectory cleanup.
        with tempfile.TemporaryDirectory(prefix=".test-stage-", dir=ROOT) as tmp:
            out = Path(tmp) / "knight_sprites"
            manifest = forge_sprite_package(
                "test knight", name="knight", output_root=out, cols=2, rows=1, cell=64,
                backend="procedural", seed=7,
            )
            manifest_path = out / "pack_manifest.json"
            self.assertTrue(manifest_path.is_file())
            on_disk = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest, on_disk)
            files = on_disk["files"]
            self_entry = [e for e in files if e["path"] == "pack_manifest.json"]
            self.assertEqual(self_entry, [{"path": "pack_manifest.json", "self": True}])
            self.assertEqual(on_disk["file_count"], len(files))
            _verify_entries(out, files)


if __name__ == "__main__":
    unittest.main()
