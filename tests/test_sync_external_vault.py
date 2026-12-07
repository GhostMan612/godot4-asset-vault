"""S5: the manifest generator must never wipe hand-maintained sections or
emit UNKNOWN license rows.

``write_licenses_and_manifest`` owns only the generated pack-table region
between ``<!-- SYNC_PACK_TABLE_START -->`` and
``<!-- SYNC_PACK_TABLE_END -->`` in ``THIRD_PARTY_LICENSES.md``; the pack
intro, CC0 PBR, OFL Fonts, and Audio Cues sections are hand-maintained and
must survive a --force run verbatim. A record with a blank, UNKNOWN, or
NOASSERTION license fails before anything is written.

Tests run against a scratch ROOT (module globals patched) so the real
manifest is never touched — except the two read-only checks at the top,
which assert the shipped manifest and the vendored LICENSE are correct.
"""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import sync_external_vault  # noqa: E402

# Records mirroring SPECS (fonts + sprites), with fixed commits so a
# re-run can prove the generated region was replaced, not duplicated.
RECORDS = [
    {
        "name": "Google Fonts Tactical HUD Set",
        "group": "fonts",
        "url": "https://github.com/google/fonts.git",
        "path": "vendor/fonts_tactical",
        "license": "SIL OFL 1.1",
        "commit": "abc1234",
        "notes": "Oxanium, Chakra Petch, Rajdhani, Barlow Condensed, B612 Mono, Share Tech Mono, Black Ops One.",
    },
    {
        "name": "Superpowers Asset Packs",
        "group": "sprites",
        "url": "https://github.com/sparklinlabs/superpowers-asset-packs.git",
        "path": "vendor/cc0_topdown/superpowers",
        "license": "CC0-1.0",
        "commit": "def5678",
        "notes": "Top-down shooter and space shooter 2D sprite packs.",
    },
]

# SHA-256 of the canonical Apache License 2.0 text (apache.org
# LICENSE-2.0.txt). The vendored copy must be byte-identical to it.
APACHE_2_0_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"


def _hand_sections(text: str) -> str:
    """Everything outside the generated region — the part that must survive."""
    start = text.index(sync_external_vault.GENERATED_TABLE_START)
    end = text.index(sync_external_vault.GENERATED_TABLE_END)
    return text[:start] + text[end + len(sync_external_vault.GENERATED_TABLE_END):]


class TestShippedManifest(unittest.TestCase):
    def test_zero_unknown_rows(self):
        text = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        self.assertNotIn("UNKNOWN", text)

    def test_audio_cues_are_original_procedural(self):
        text = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        for cue in (
            "sfx_breach_charge",
            "sfx_door_unlock",
            "sfx_flashbang_pop",
            "sfx_suppressed_shot",
            "ui_click_tactical",
            "ui_confirm_go",
            "ui_error_blocked",
            "ui_waypoint_place",
        ):
            self.assertIn(f"| `{cue}` |", text)
            row = next(line for line in text.splitlines() if f"| `{cue}` |" in line)
            self.assertIn("ORIGINAL_PROCEDURAL", row, row)
        self.assertIn("tools/bootstrap_vault.py", text)
        self.assertIn("PROVENANCE.md", text)

    def test_apache_license_vendored(self):
        license_path = ROOT / "vendor" / "fonts_tactical" / "LICENSE"
        self.assertTrue(license_path.is_file(), "vendor/fonts_tactical/LICENSE missing")
        data = license_path.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), APACHE_2_0_SHA256)
        text = data.decode("utf-8")
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0, January 2004", text)
        self.assertIn("END OF TERMS AND CONDITIONS", text)

    def test_scaffolding_row_in_manifest(self):
        text = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        self.assertIn("google/fonts scaffolding", text)
        self.assertIn("vendor/fonts_tactical/LICENSE", text)
        row = next(line for line in text.splitlines() if "google/fonts scaffolding" in line)
        self.assertIn("Apache-2.0", row, row)

    def test_specs_carry_usable_licenses(self):
        for spec in sync_external_vault.SPECS:
            self.assertNotIn(spec.license_name, sync_external_vault.FORBIDDEN_LICENSES, spec.name)


class TestWriteLicensesAndManifest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.scratch = Path(self._tmp.name)
        self._orig_root = sync_external_vault.ROOT
        self._orig_vendor = sync_external_vault.VENDOR_DIR
        sync_external_vault.ROOT = self.scratch
        sync_external_vault.VENDOR_DIR = self.scratch / "vendor"

    def tearDown(self):
        sync_external_vault.ROOT = self._orig_root
        sync_external_vault.VENDOR_DIR = self._orig_vendor
        self._tmp.cleanup()

    def _manifest_path(self) -> Path:
        return self.scratch / "THIRD_PARTY_LICENSES.md"

    def test_fresh_manifest_written_with_markers(self):
        sync_external_vault.write_licenses_and_manifest(RECORDS, dry_run=False)
        text = self._manifest_path().read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Third-Party Asset Licenses\n"))
        self.assertIn(sync_external_vault.GENERATED_TABLE_START, text)
        self.assertIn(sync_external_vault.GENERATED_TABLE_END, text)
        self.assertIn("| Google Fonts Tactical HUD Set | `fonts` | SIL OFL 1.1 |", text)
        self.assertIn("| Superpowers Asset Packs | `sprites` | CC0-1.0 |", text)
        manifest = json.loads((self.scratch / "vendor" / "vendor_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["packs"]), 2)
        self.assertEqual(manifest["packs"][0]["license"], "SIL OFL 1.1")

    def test_force_run_preserves_all_four_hand_sections(self):
        # Legacy manifest: the real shipped file, which has no generated
        # markers yet. A --force write must preserve every hand section.
        real = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        self._manifest_path().write_text(real, encoding="utf-8")
        sync_external_vault.write_licenses_and_manifest(RECORDS, dry_run=False)
        text = self._manifest_path().read_text(encoding="utf-8")
        # Pack intro.
        self.assertIn("- **sparklinlabs/superpowers-asset-packs**", text)
        self.assertIn("Both packs supply only the floor atlases", text)
        # CC0 PBR section.
        self.assertIn("<!-- CC0_PBR_START -->", text)
        self.assertIn("<!-- CC0_PBR_END -->", text)
        self.assertIn("| `acg_bricks097` | ambientCG | CC0-1.0 |", text)
        # OFL Fonts section, including the S5 scaffolding row.
        self.assertIn("## OFL Fonts (google/fonts vendored slice)", text)
        self.assertIn("| B612 Mono |", text)
        self.assertIn("google/fonts scaffolding", text)
        self.assertIn("vendor/fonts_tactical/LICENSE", text)
        # Audio Cues section, corrected rows.
        self.assertIn("<!-- AUDIO_START -->", text)
        self.assertIn("<!-- AUDIO_END -->", text)
        self.assertIn("| `sfx_breach_charge` | sfx | ORIGINAL_PROCEDURAL |", text)
        # No UNKNOWN anywhere, and the generated block is present.
        self.assertNotIn("UNKNOWN", text)
        self.assertIn(sync_external_vault.GENERATED_TABLE_START, text)
        self.assertIn("| Google Fonts Tactical HUD Set | `fonts` | SIL OFL 1.1 |", text)

    def test_second_force_run_replaces_only_generated_region(self):
        real = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        self._manifest_path().write_text(real, encoding="utf-8")
        sync_external_vault.write_licenses_and_manifest(RECORDS, dry_run=False)
        first = self._manifest_path().read_text(encoding="utf-8")
        updated = [dict(r, commit="9999999") if r["group"] == "fonts" else r for r in RECORDS]
        sync_external_vault.write_licenses_and_manifest(updated, dry_run=False)
        second = self._manifest_path().read_text(encoding="utf-8")
        self.assertEqual(_hand_sections(first), _hand_sections(second))
        self.assertEqual(second.count(sync_external_vault.GENERATED_TABLE_START), 1)
        self.assertIn("9999999", second)
        self.assertNotIn("abc1234", second)

    def test_unknown_license_record_raises_and_writes_nothing(self):
        for bad in ("UNKNOWN", "", "NOASSERTION"):
            with self.subTest(license=bad):
                bad_records = [dict(RECORDS[0], license=bad)]
                with self.assertRaises(ValueError):
                    sync_external_vault.write_licenses_and_manifest(bad_records, dry_run=False)
                self.assertFalse(self._manifest_path().exists())
                self.assertFalse((self.scratch / "vendor" / "vendor_manifest.json").exists())
        # A record with no license key at all is equally unusable.
        with self.assertRaises(ValueError):
            sync_external_vault.write_licenses_and_manifest(
                [{k: v for k, v in RECORDS[0].items() if k != "license"}], dry_run=False
            )
        self.assertFalse(self._manifest_path().exists())

    def test_dry_run_writes_nothing(self):
        real = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        self._manifest_path().write_text(real, encoding="utf-8")
        sync_external_vault.write_licenses_and_manifest(RECORDS, dry_run=True)
        self.assertEqual(self._manifest_path().read_text(encoding="utf-8"), real)
        self.assertFalse((self.scratch / "vendor" / "vendor_manifest.json").exists())

    def test_markers_out_of_order_raise(self):
        self._manifest_path().write_text(
            "# Third-Party Asset Licenses\n\n"
            f"{sync_external_vault.GENERATED_TABLE_END}\n"
            f"{sync_external_vault.GENERATED_TABLE_START}\n",
            encoding="utf-8",
        )
        with self.assertRaises(ValueError):
            sync_external_vault.write_licenses_and_manifest(RECORDS, dry_run=False)

    def test_legacy_manifest_without_title_raises(self):
        self._manifest_path().write_text("No title line here.\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            sync_external_vault.write_licenses_and_manifest(RECORDS, dry_run=False)


if __name__ == "__main__":
    unittest.main()
