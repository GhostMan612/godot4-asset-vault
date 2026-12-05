#!/usr/bin/env python3
# ============================================================
# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.
# ============================================================
"""Rebuild ASSET_MANIFEST.json, the vault's hashed asset inventory.

Scope (exactly what the committed manifest covers, nothing more):

- ``themes/`` — the five theme atlas PNGs (25 files). Provenance is read
  per file from each theme's ``theme_meta.json`` ``files`` map (P16):
  floor atlases are ``CC0_CURATED``, wall/props atlases are
  ``ORIGINAL_PROCEDURAL``. A file with no readable provenance is labelled
  ``UNVERIFIED``, never guessed.
- ``vendor/cc0_topdown/`` — the vendored CC0 top-down packs (327 files).
  Provenance is ``CC0``, as recorded by the packs themselves:
  ``vendor/cc0_topdown/dungeon/ASSETS-MANIFEST.md`` (0x72 DungeonTileset II
  + Kenney, CC0) and ``vendor/cc0_topdown/superpowers/README.md`` /
  ``LICENSE.txt`` (sparklinlabs/superpowers-asset-packs, CC0 1.0).

Everything else in the repo is OUT of scope for this writer: ``manifest.json``
is a separate, hash-less TacPlanShooter pack catalog (``tacplanshooter/``
only), and ``tacplanshooter_hd/``, ``sovereign_nodes_hd/``,
``pathfinder_god_hd/``, the rest of ``vendor/`` and the other top-level
packs are indexed in neither manifest. Their provenance is unknown or
unverified, so this writer does not claim them. See README.md.

Excluded suffixes (exactly what the committed manifest excludes): Godot
import sidecars (``.import``), metadata and scripts (``.json``, ``.gd``,
``.gd.uid``), and docs (``.md``, ``.txt``). Everything else under the scan
roots is inventoried, including extensionless files such as
``vendor/cc0_topdown/dungeon/LICENSE`` and ``.gitattributes``.

Order is STABLE, not sorted. The committed manifest's entry order is a
historical artifact (two-phase generation in commit 89e244a: the
``dungeon/game`` block sits after all of ``superpowers/``), and no
deterministic walk or sort reproduces it — a single recursive walk cannot
even yield that order, since it visits ``dungeon/game`` before leaving
``dungeon/``. So the writer preserves the existing manifest's entry order
for files still on disk and appends genuinely new files in
case-insensitive path order. Every content field (bytes, dimensions, rgba,
sha256, provenance) is recomputed from disk on every run; only the order
is pinned. A fresh generation with no prior manifest starts from
case-insensitive path order instead.

This writer is a pure manifest builder. It deliberately does NOT run
``tools/bootstrap_vault.py`` or ``tools/build_theme_packs.py`` (the old
writer did): those regenerate asset bytes — ``build_theme_packs.py`` would
overwrite the CC0-packed theme art with procedural art and break every
recorded theme hash. Build art with those tools; index it with this one.

Usage: ``python3 tools/build_all_assets.py`` (requires Pillow).
Re-running it reproduces the committed ``ASSET_MANIFEST.json`` byte-for-byte.
"""

import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "ASSET_MANIFEST.json"

SCAN_ROOTS = (ROOT / "themes", ROOT / "vendor" / "cc0_topdown")

# Suffixes the committed manifest excludes; see the module docstring.
EXCLUDED_SUFFIXES = {".import", ".json", ".gd", ".uid", ".md", ".txt"}

# Image formats we read dimensions/alpha for. Every other format gets
# dimensions=None, rgba=False, matching the committed manifest.
IMAGE_SUFFIXES = {".png", ".svg"}

VENDOR_PROVENANCE = "CC0"
UNKNOWN_PROVENANCE = "UNVERIFIED"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def image_info(path: Path) -> tuple:
    """(dimensions, rgba) for PNG/SVG, else (None, False)."""
    if path.suffix.lower() not in IMAGE_SUFFIXES:
        return None, False
    try:
        im = Image.open(path)
        return list(im.size), "A" in im.getbands()
    except Exception:
        return None, False


def theme_file_provenance(theme_dir: Path, filename: str, cache: dict) -> str:
    """Per-file provenance from a theme's theme_meta.json ``files`` map (P16).

    Falls back to the old whole-theme ``provenance`` key if a meta file
    still uses it; anything unreadable or unlabeled is UNVERIFIED.
    """
    if theme_dir not in cache:
        files: dict = {}
        legacy = None
        try:
            meta = json.loads((theme_dir / "theme_meta.json").read_text(encoding="utf-8"))
            if isinstance(meta.get("files"), dict):
                files = meta["files"]
            legacy = meta.get("provenance")
        except (OSError, ValueError):
            files, legacy = {}, None
        cache[theme_dir] = (files, legacy)
    files, legacy = cache[theme_dir]
    entry = files.get(filename)
    if isinstance(entry, dict):
        provenance = entry.get("provenance")
        if isinstance(provenance, str) and provenance:
            return provenance
    if isinstance(legacy, str) and legacy:
        return legacy
    return UNKNOWN_PROVENANCE


def provenance_for(path: Path, cache: dict) -> str:
    rel = path.relative_to(ROOT)
    if rel.parts[0] == "themes" and len(rel.parts) >= 3:
        return theme_file_provenance(ROOT / "themes" / rel.parts[1], rel.name, cache)
    if rel.parts[0] == "vendor":
        return VENDOR_PROVENANCE
    return UNKNOWN_PROVENANCE


def collect() -> list:
    """Scan the roots and build entries (content recomputed from disk)."""
    cache: dict = {}
    entries = []
    for base in SCAN_ROOTS:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            dims, alpha = image_info(path)
            # Key order is the committed manifest's insertion order.
            entries.append({
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "dimensions": dims,
                "rgba": alpha,
                "sha256": digest(path),
                "provenance": provenance_for(path, cache),
            })
    return entries


def previous_order() -> list:
    """Entry paths in the existing manifest's order, or [] if none."""
    if not MANIFEST.exists():
        return []
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        return [e["path"] for e in data["assets"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def order_entries(entries: list) -> list:
    """Stable order: keep the previous manifest's order, append new files sorted."""
    by_path = {e["path"]: e for e in entries}
    prev = previous_order()
    ordered = [by_path[p] for p in prev if p in by_path]
    seen = {e["path"] for e in ordered}
    ordered.extend(sorted(
        (e for e in entries if e["path"] not in seen),
        key=lambda e: e["path"].lower(),
    ))
    if not prev:
        print("note: no usable prior manifest; entries are in case-insensitive path order")
    dropped = [p for p in prev if p not in by_path]
    if dropped:
        print(f"warning: {len(dropped)} previously indexed file(s) no longer on disk and dropped from the manifest")
        for p in dropped:
            print(f"  dropped: {p}")
    return ordered


def main() -> None:
    entries = order_entries(collect())
    MANIFEST.write_text(json.dumps({"assets": entries}, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {len(entries)} assets")


if __name__ == "__main__":
    main()
