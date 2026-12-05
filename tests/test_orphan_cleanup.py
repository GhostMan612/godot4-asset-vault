"""Tests for P40 (M40, m7, m29): no orphaned tools, no vendored
upstream dotfiles, and the HD icon/screen sets are documented.

- Every tools/*.py is referenced by name somewhere outside tests/
  (code import, docs, packs.json, workflow, README) — a tool with
  zero references is an orphan again.
- No dotfiles live under vendor/ (the upstream .gitignore /
  .gitattributes / .gitmodules templates were removed).
- The 20 HD Android icon/screen files exist and are documented as
  the canonical sets for the games' Android exports (they are kept,
  not deleted: the masters have no regenerator in this repo).
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Roots searched for references to a tool name. tests/ is excluded on
# purpose: a test importing a tool does not make the tool live.
SEARCH_ROOTS = [
    ROOT / "tools",
    ROOT / "studio_service",
    ROOT / "docs",
    ROOT / "showcase",
    ROOT / ".github",
    ROOT / "README.md",
    ROOT / "PROVENANCE.md",
    ROOT / "THIRD_PARTY_LICENSES.md",
    ROOT / "packs.json",
    ROOT / "manifest.json",
    ROOT / "ASSET_MANIFEST.json",
    ROOT / "mcp-config.example.json",
]

SEARCH_SUFFIXES = {".py", ".md", ".json", ".yml", ".gd", ".tres", ".godot"}


def _references(tool_name: str, self_path: Path) -> list[str]:
    hits = []
    for root in SEARCH_ROOTS:
        if not root.exists():
            continue
        files = [root] if root.is_file() else [
            p for p in root.rglob("*")
            if p.is_file() and p.suffix in SEARCH_SUFFIXES
        ]
        for path in files:
            if path.resolve() == self_path.resolve():
                continue
            try:
                text = path.read_text(errors="ignore")
            except OSError:
                continue
            if tool_name in text:
                hits.append(str(path.relative_to(ROOT)))
    return hits


class TestNoOrphanTools(unittest.TestCase):
    def test_every_tool_is_referenced(self):
        for path in sorted((ROOT / "tools").glob("*.py")):
            hits = _references(path.stem, path)
            self.assertTrue(hits, f"{path.name} is orphaned (zero references)")


class TestNoVendoredDotfiles(unittest.TestCase):
    def test_no_dotfiles_under_vendor(self):
        dotfiles = [
            str(p.relative_to(ROOT))
            for p in (ROOT / "vendor").rglob("*")
            if p.is_file() and p.name.startswith(".")
        ]
        self.assertEqual(dotfiles, [])


class TestHdIconSetsDocumented(unittest.TestCase):
    def test_icon_and_screen_files_exist_and_are_documented(self):
        catalog = json.loads((ROOT / "packs.json").read_text())
        readme = (ROOT / "README.md").read_text()
        icon_files = []
        for pack_dir in ("tacplanshooter_hd", "sovereign_nodes_hd"):
            for sub in ("android_icons", "app_icons", "screens"):
                icon_files.extend((ROOT / pack_dir / sub).rglob("*"))
        icon_files = [p for p in icon_files if p.is_file()]
        self.assertEqual(len(icon_files), 20)
        for pack in catalog["packs"]:
            if pack["name"] in ("tacplanshooter_hd", "sovereign_nodes_hd"):
                self.assertIn("Android launcher icons", pack["description"], pack["name"])
                self.assertIn("Android launcher icons", readme, pack["name"])


if __name__ == "__main__":
    unittest.main()
