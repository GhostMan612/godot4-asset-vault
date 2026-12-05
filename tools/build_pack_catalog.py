"""Build and verify the pack catalog, packs.json (P39 / M39).

Every content pack in the vault gets one catalog entry: name, version,
file count, total bytes, a content digest (SHA-256 over the sorted
``<file-sha256>  <repo-relative path>`` listing), provenance, and the
command that regenerates it. A consumer names a pack + version and
gets a verified artifact:

    python3 tools/build_pack_catalog.py --pack tacplanshooter_hd --version 1.0.0

which exits 0 and prints the pack path only when the on-disk bytes
match the catalog digest for that version, and exits 1 otherwise.
``--check`` verifies every pack in the catalog against the tree.

Versions are 1.0.0 for all packs at catalog creation: no pack has ever
had a version before. The version bumps when the pack's contents
change (the digest changes with them); the catalog must be
regenerated at the same time (``python3 tools/build_pack_catalog.py``).
See docs/PACKS.md for the policy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "packs.json"
CATALOG_VERSION = 1
INITIAL_VERSION = "1.0.0"

# name, path, description, provenance, provenance_ref, regenerate, notes.
PACKS = [
    {
        "name": "tacplanshooter",
        "path": "tacplanshooter",
        "description": "Original TacPlanShooter pack: penthouse tilesets, sprites, shaders, materials, UI and packed audio cues for the TacPlanShooter tactical planner (Godot 4.0+, gl_compatibility).",
        "provenance": "ORIGINAL_PROCEDURAL (generated art) + packed audio; per-file inventory in manifest.json (71 assets).",
        "provenance_ref": "manifest.json, PROVENANCE.md",
        "regenerate": [
            "python3 tools/bootstrap_vault.py",
            "python3 tools/pack_audio_assets.py --cue-sheet audio/cue_sheet.json",
        ],
        "regenerate_notes": "bootstrap_vault.py redraws the tilesets and rewrites manifest.json; the audio packer packs the cues in audio/cue_sheet.json.",
    },
    {
        "name": "tacplanshooter_hd",
        "path": "tacplanshooter_hd",
        "description": "TacPlanShooter HD 2.5D pack: CanvasTexture / TileSet / SpriteFrames resources, 8-direction unit atlases, screens and shaders. Android launcher icons (android_icons/) and splash screens (screens/) are the canonical sets for the game's Android export, consumed downstream by the game repo (byte-identical copies vendored in TacPlanShooter) — no vault tool reads them.",
        "provenance": "Pre-existing sheet art + generated .tres resources; per-pack manifests in manifest_25d_hd.json and units_8dir_manifest.json.",
        "provenance_ref": "PROVENANCE.md (HD 2.5D packs), manifest_25d_hd.json",
        "regenerate": [
            "python3 tools/pack_hd_25d_resources.py",
            "python3 tools/pack_8dir_sprite3d_atlas.py",
        ],
        "regenerate_notes": "Reproduces the .tres resources byte-identically from the sheet PNGs; the sheets themselves are pre-existing art and are NOT regenerated. pack_8dir_sprite3d_atlas.py slices the 8-direction unit atlases from tacplanshooter_hd/raw/ (KNOWN DRIFT: re-running regenerates PNGs whose pixels differ from the committed sheets; the .tres resources reproduce byte-identically).",
    },
    {
        "name": "sovereign_nodes_hd",
        "path": "sovereign_nodes_hd",
        "description": "Sovereign Nodes HD 2.5D pack: CanvasTexture / TileSet / SpriteFrames resources, boss sheets (Grand Censor), app icons, screens and shaders. Android launcher icons (app_icons/) and splash screens (screens/) are the canonical sets for the game's Android export, consumed downstream — the vault is the only copy; no vault tool reads them.",
        "provenance": "Pre-existing sheet art + generated .tres resources; per-pack manifest in manifest_sovereign_nodes_hd.json and hd_expansion_manifest.json.",
        "provenance_ref": "PROVENANCE.md (HD 2.5D packs), manifest_sovereign_nodes_hd.json",
        "regenerate": ["python3 tools/pack_hd_25d_resources.py"],
        "regenerate_notes": "Reproduces the .tres resources byte-identically from the sheet PNGs; the sheets themselves are pre-existing art and are NOT regenerated. The Grand Censor boss has a ROSTER entry but no raw file — its sheets are hand-authored art.",
    },
    {
        "name": "pathfinder_god_hd",
        "path": "pathfinder_god_hd",
        "description": "Pathfinder God HD pack: sliced token sheets and HUD/UI components for the Pathfinder God tabletop hub.",
        "provenance": "Sliced from raw art in pathfinder_god_hd/raw/ (tokens_raw.jpg, hud_ui_raw.jpg); per-pack manifest in pack_manifest.json.",
        "provenance_ref": "pack_manifest.json, PROVENANCE.md",
        "regenerate": ["python3 tools/pack_pathfinder_god_pack.py"],
        "regenerate_notes": "Needs pathfinder_god_hd/raw/tokens_raw.jpg and hud_ui_raw.jpg. KNOWN DRIFT: re-running regenerates PNGs whose pixels differ from the committed sheets (packed with a different pipeline version) — do not re-run to 'fix' the pack.",
    },
    {
        "name": "themes",
        "path": "themes",
        "description": "Five theme atlases (tactical_compound, industrial_warehouse, moonbase_lab, bank_vault, ancestral_crypt): floor, wall and props atlases + normal maps, with a theme registry for Godot.",
        "provenance": "Mixed per file: floor atlases CC0_CURATED (sparklinlabs/superpowers-asset-packs, seloc0des/godot-dungeon-starter); wall/props atlases ORIGINAL_PROCEDURAL. Per-file record in each theme's theme_meta.json and ASSET_MANIFEST.json.",
        "provenance_ref": "PROVENANCE.md, THIRD_PARTY_LICENSES.md, ASSET_MANIFEST.json",
        "regenerate": [
            "python3 tools/pack_cc0_themes.py",
            "python3 tools/build_theme_packs.py",
        ],
        "regenerate_notes": "pack_cc0_themes.py packs the CC0 floor atlases (normal strength 2.0); build_theme_packs.py generates the procedural walls/props (normal strength 1.6).",
    },
    {
        "name": "vendor",
        "path": "vendor",
        "description": "Vendored third-party packs: CC0 top-down art (superpowers asset packs, 0x72 DungeonTileset II), tactical fonts, and CC0 PBR materials (Poly Haven, ambientCG). 60% of the tree by file count.",
        "provenance": "CC0 1.0 throughout (verified vendor packs); PBR per-material record in vendor/pbr_manifest.json; pack licenses in THIRD_PARTY_LICENSES.md.",
        "provenance_ref": "THIRD_PARTY_LICENSES.md, vendor/pbr_manifest.json, ASSET_MANIFEST.json",
        "regenerate": [
            "python3 tools/sync_cc0_pbr_api.py",
            "python3 tools/sync_external_vault.py",
        ],
        "regenerate_notes": "Re-downloads from the upstream sources (network): ambientCG / Poly Haven for PBR, the upstream CC0 packs for the top-down art. Only re-sync from the verified sources listed in THIRD_PARTY_LICENSES.md.",
    },
]


def pack_files(pack_dir: Path) -> list[Path]:
    """Every regular file under the pack dir, sorted by repo-relative path."""
    return sorted(
        (p for p in pack_dir.rglob("*") if p.is_file()),
        key=lambda p: p.relative_to(pack_dir).as_posix(),
    )


def pack_digest(pack_dir: Path) -> tuple[str, int, int]:
    """(sha256, file count, total bytes) for a pack dir.

    The digest is SHA-256 over the sorted sha256sum-style listing
    (``<file-sha256>  <path-relative-to-pack>`` per line), so any
    added, removed, or changed file changes the digest.
    """
    listing = hashlib.sha256()
    total_bytes = 0
    files = pack_files(pack_dir)
    for path in files:
        data = path.read_bytes()
        total_bytes += len(data)
        file_sha = hashlib.sha256(data).hexdigest()
        rel = path.relative_to(pack_dir).as_posix()
        listing.update(f"{file_sha}  {rel}\n".encode("utf-8"))
    return listing.hexdigest(), len(files), total_bytes


def build_catalog(root: Path = ROOT) -> dict:
    packs = []
    for spec in PACKS:
        pack_dir = root / spec["path"]
        sha256, files, total_bytes = pack_digest(pack_dir)
        packs.append(
            {
                "name": spec["name"],
                "version": INITIAL_VERSION,
                "path": spec["path"],
                "description": spec["description"],
                "files": files,
                "bytes": total_bytes,
                "sha256": sha256,
                "provenance": spec["provenance"],
                "provenance_ref": spec["provenance_ref"],
                "regenerate": spec["regenerate"],
                "regenerate_notes": spec["regenerate_notes"],
            }
        )
    return {"catalog_version": CATALOG_VERSION, "packs": packs}


def _find_pack(catalog: dict, name: str) -> dict | None:
    for pack in catalog["packs"]:
        if pack["name"] == name:
            return pack
    return None


def verify_pack(catalog: dict, name: str, version: str, root: Path = ROOT) -> tuple[bool, str]:
    """Verify one pack by name+version. Returns (ok, message)."""
    pack = _find_pack(catalog, name)
    if pack is None:
        return False, f"unknown pack: {name!r} (known: {', '.join(p['name'] for p in catalog['packs'])})"
    if pack["version"] != version:
        return False, (
            f"pack {name!r} is version {pack['version']}, not {version!r} — "
            "the catalog has no entry for that version"
        )
    pack_dir = root / pack["path"]
    if not pack_dir.is_dir():
        return False, f"pack {name!r} directory missing: {pack_dir}"
    sha256, files, total_bytes = pack_digest(pack_dir)
    if sha256 != pack["sha256"]:
        return False, (
            f"pack {name!r} v{version} digest mismatch: catalog {pack['sha256'][:16]}… "
            f"vs on-disk {sha256[:16]}… ({files} files, {total_bytes} bytes) — "
            "the pack changed since the catalog was built"
        )
    return True, f"pack {name!r} v{version} verified: {pack['path']} ({files} files, {total_bytes} bytes)"


def verify_catalog(catalog: dict, root: Path = ROOT) -> list[str]:
    """Verify every pack in the catalog. Returns a list of failures (empty = ok)."""
    failures = []
    for pack in catalog["packs"]:
        ok, msg = verify_pack(catalog, pack["name"], pack["version"], root)
        if not ok:
            failures.append(msg)
    return failures


def load_catalog(path: Path = CATALOG_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and verify the pack catalog (packs.json).")
    parser.add_argument("--output", default=str(CATALOG_PATH), help="catalog path to write (default: packs.json)")
    parser.add_argument("--check", action="store_true", help="verify packs.json against the tree instead of rebuilding it")
    parser.add_argument("--pack", help="verify one pack by name and print its path on success")
    parser.add_argument("--version", default=INITIAL_VERSION, help="version to verify (default: 1.0.0)")
    args = parser.parse_args(argv)

    if args.pack:
        catalog = load_catalog()
        ok, msg = verify_pack(catalog, args.pack, args.version)
        print(msg)
        if ok:
            print(_find_pack(catalog, args.pack)["path"])
        return 0 if ok else 1

    if args.check:
        catalog = load_catalog()
        failures = verify_catalog(catalog)
        if failures:
            for failure in failures:
                print(f"FAIL: {failure}", file=sys.stderr)
            return 1
        print(f"OK: all {len(catalog['packs'])} packs verified against packs.json")
        return 0

    catalog = build_catalog()
    out = Path(args.output)
    out.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    for pack in catalog["packs"]:
        print(f"{pack['name']} v{pack['version']}: {pack['files']} files, {pack['bytes']} bytes, sha256 {pack['sha256'][:16]}…")
    print(f"WROTE: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
