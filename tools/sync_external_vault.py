# As Above, So Below. As Within, So Without.
# The Future Dictates the Past and the Past is Always Present.
"""Mirror verified CC0/MIT/OFL asset packs into godot4-asset-vault.

Safety model (M5 fix)
---------------------
Every pack in ``SPECS`` targets a path that actually exists in this repo
(see the inventory note on each spec). Packs that were never vendored were
removed from ``SPECS`` instead of being pointed at invented destinations;
they are listed in ``REMOVED_SPECS`` below so a future re-add is deliberate.

Destructive behaviour is gated behind ``--force``:

* Default (no flags) and ``--dry-run``: dry run. Nothing is deleted,
  cloned, or written. For each pack the run reports what *would* happen:
  an already-present pack is reported as present (a real run with
  ``--force`` would delete and re-fetch it) and a missing pack is reported
  with the clone commands that would run. ``THIRD_PARTY_LICENSES.md`` and
  ``vendor/vendor_manifest.json`` are never written in a dry run.
* ``--force``: real sync. ``shutil.rmtree(dest)`` runs only in this mode,
  only for a destination that exists, and only for a destination inside
  ``vendor/``.
* ``--force`` also rewrites ``THIRD_PARTY_LICENSES.md`` — but only the
  generated pack-table region between ``<!-- SYNC_PACK_TABLE_START -->``
  and ``<!-- SYNC_PACK_TABLE_END -->``. The hand-maintained sections
  (pack intro, CC0 PBR, OFL Fonts, Audio Cues) are preserved verbatim;
  a legacy manifest without the markers gets the block inserted after
  its title line. A record with a blank, UNKNOWN, or NOASSERTION license
  fails the run before anything is written (S5).

``--dry-run`` and ``--force`` are mutually exclusive. There is no flag
combination that deletes anything by accident: a bare
``python3 tools/sync_external_vault.py`` is a dry run.

This tool performs no network access in a dry run. A real sync clones the
upstream repos listed in ``SPECS``; verify those URLs by hand before
passing ``--force``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = ROOT / "vendor"


# Markers delimiting the region of THIRD_PARTY_LICENSES.md that this tool
# owns. Everything outside the markers is hand-maintained (the pack intro,
# the CC0 PBR section, the OFL Fonts section, the Audio Cues section) and is
# never touched by a --force run: the generator replaces only the marked
# region in place. S5: the old writer wholesale-overwrote the manifest,
# which would have wiped the three hand-maintained sections on the first
# --force run.
GENERATED_TABLE_START = "<!-- SYNC_PACK_TABLE_START -->"
GENERATED_TABLE_END = "<!-- SYNC_PACK_TABLE_END -->"

# Licenses the generator will never emit. A record carrying one of these
# means the sync spec is wrong (or a pack arrived unlicensed) -- fail
# before writing anything instead of emitting an UNKNOWN row that a
# downstream license gate would then have to catch. S5.
FORBIDDEN_LICENSES = frozenset({"", "UNKNOWN", "NOASSERTION"})


@dataclass
class MirrorSpec:
    name: str
    group: str
    url: str
    target_rel: str
    license_name: str
    notes: str
    sparse_paths: list[str] = field(default_factory=list)


# Every target below was verified against the tree on 2026-12-04:
#   vendor/fonts_tactical/      -- 5.7 MB, 7 OFL families, 42 TTFs
#   vendor/cc0_topdown/superpowers/ -- top-down-shooter + space-shooter
SPECS: list[MirrorSpec] = [
    MirrorSpec(
        name="Google Fonts Tactical HUD Set",
        group="fonts",
        url="https://github.com/google/fonts.git",
        target_rel="vendor/fonts_tactical",
        license_name="SIL OFL 1.1",
        notes="Oxanium, Chakra Petch, Rajdhani, Barlow Condensed, B612 Mono, Share Tech Mono, Black Ops One.",
        sparse_paths=[
            "ofl/oxanium",
            "ofl/chakrapetch",
            "ofl/rajdhani",
            "ofl/barlowcondensed",
            "ofl/b612mono",
            "ofl/sharetechmono",
            "ofl/blackopsone",
        ],
    ),
    MirrorSpec(
        name="Superpowers Asset Packs",
        group="sprites",
        url="https://github.com/sparklinlabs/superpowers-asset-packs.git",
        # Was "vendor/sprites_superpowers": that path never existed. The
        # pack lives at vendor/cc0_topdown/superpowers/ (top-down-shooter
        # and space-shooter), matching this spec's sparse_paths.
        target_rel="vendor/cc0_topdown/superpowers",
        license_name="CC0-1.0",
        notes="Top-down shooter and space shooter 2D sprite packs.",
        sparse_paths=["top-down-shooter", "space-shooter", "README.md"],
    ),
]


# Specs removed by the M5 fix (2026-12-04). Each of these pointed at a
# vendor/ path that never existed, and no copy of the pack exists anywhere
# else in this tree -- nothing under vendor/ (or elsewhere) holds these
# assets, and no doc, workflow, or script references them. They were
# removed rather than re-pointed: inventing a destination for a pack that
# was never vendored would repeat the original bug. To re-add one, vendor
# the pack first, then add a MirrorSpec whose target_rel is the real path.
REMOVED_SPECS: list[dict[str, str]] = [
    {
        "name": "Free Firearm Sound Library",
        "old_target": "vendor/sfx_firearms",
        "reason": "Never vendored: no sfx_firearms (or any firearm SFX) anywhere in the tree.",
    },
    {
        "name": "Kenney Interface Sounds (WAV)",
        "old_target": "vendor/sfx_kenney_interface",
        "reason": "Never vendored: no Kenney interface sounds anywhere in the tree.",
    },
    {
        "name": "Kenney UI Audio (WAV)",
        "old_target": "vendor/sfx_kenney_ui",
        "reason": "Never vendored: no Kenney UI audio anywhere in the tree.",
    },
    {
        "name": "Tabler Icons",
        "old_target": "vendor/icons_tabler",
        "reason": "Never vendored: no Tabler icons anywhere in the tree.",
    },
    {
        "name": "Lucide Icons",
        "old_target": "vendor/icons_lucide",
        "reason": "Never vendored: no Lucide icons anywhere in the tree.",
    },
    {
        "name": "plinkfx Procedural Tactical SFX",
        "old_target": "vendor/sfx_plinkfx",
        "reason": "Never vendored: no plinkfx output anywhere in the tree; the old run_plinkfx() generated into a nonexistent path.",
    },
]


def run_cmd(cmd: list[str], cwd: Path | None = None, dry_run: bool = False) -> str:
    printable = " ".join(cmd)
    if dry_run:
        print(f"[dry-run] {printable}")
        return "dry-run"
    res = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, check=True)
    return res.stdout.strip()


def sync_repo(spec: MirrorSpec, dry_run: bool = False) -> dict:
    dest = ROOT / spec.target_rel
    # Belt and braces: a sync target must live inside vendor/. A spec that
    # escapes it is a bug, not something to delete-and-clone over.
    if VENDOR_DIR not in dest.parents:
        raise ValueError(f"Refusing to sync {spec.name}: target {spec.target_rel} is outside vendor/")

    if dry_run:
        # Dry run is a strict no-op: no rmtree, no mkdir, no clone, no
        # writes. Report what a --force run would do instead.
        if dest.exists():
            print(
                f"[dry-run] {spec.name}: already present at {spec.target_rel} -- "
                "no change. (A --force run would delete it and re-clone.)"
            )
            commit = "already-present"
        else:
            print(f"[dry-run] {spec.name}: missing at {spec.target_rel} -- would clone {spec.url}")
            if spec.sparse_paths:
                run_cmd(
                    ["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", spec.url, str(dest)],
                    dry_run=True,
                )
                run_cmd(["git", "-C", str(dest), "sparse-checkout", "set", *spec.sparse_paths], dry_run=True)
            else:
                run_cmd(["git", "clone", "--depth", "1", spec.url, str(dest)], dry_run=True)
            commit = "dry-run"
        return {
            "name": spec.name,
            "group": spec.group,
            "url": spec.url,
            "path": spec.target_rel,
            "license": spec.license_name,
            "commit": commit,
            "notes": spec.notes,
        }

    # Real sync: only reachable with --force (see main()).
    if dest.exists():
        print(f"[force] Deleting existing {spec.target_rel} before re-clone.")
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    if spec.sparse_paths:
        run_cmd(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", spec.url, str(dest)])
        run_cmd(["git", "-C", str(dest), "sparse-checkout", "set", *spec.sparse_paths])
    else:
        run_cmd(["git", "clone", "--depth", "1", spec.url, str(dest)])

    commit_sha = run_cmd(["git", "-C", str(dest), "rev-parse", "--short", "HEAD"])
    git_dir = dest / ".git"
    if git_dir.exists():
        shutil.rmtree(git_dir)

    return {
        "name": spec.name,
        "group": spec.group,
        "url": spec.url,
        "path": spec.target_rel,
        "license": spec.license_name,
        "commit": commit_sha,
        "notes": spec.notes,
    }


def _generated_table_block(records: list[dict]) -> list[str]:
    lines = [
        GENERATED_TABLE_START,
        "",
        f"Generated: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}` by `tools/sync_external_vault.py`.",
        "",
        "| Pack | Group | License | Path | Upstream | Commit |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in records:
        lines.append(
            f"| {r['name']} | `{r['group']}` | {r['license']} | `{r['path']}` | {r['url']} | `{r['commit']}` |"
        )
    lines.append("")
    lines.append(GENERATED_TABLE_END)
    return lines


def _validate_records(records: list[dict]) -> None:
    for r in records:
        license_name = str(r.get("license") or "").strip()
        if license_name in FORBIDDEN_LICENSES:
            raise ValueError(
                f"Refusing to write manifest: pack {r.get('name')!r} has no usable license "
                f"({license_name or 'blank'}). Fix the MirrorSpec license_name instead of "
                "emitting an UNKNOWN row."
            )


def write_licenses_and_manifest(records: list[dict], dry_run: bool = False) -> None:
    _validate_records(records)
    block = _generated_table_block(records)
    manifest_text = json.dumps({"synced_at": datetime.now(timezone.utc).isoformat(), "packs": records}, indent=2) + "\n"

    if dry_run:
        print(f"[dry-run] Would write THIRD_PARTY_LICENSES.md ({len(records)} entries) and vendor/vendor_manifest.json")
        return

    manifest_path = ROOT / "THIRD_PARTY_LICENSES.md"
    if manifest_path.exists():
        existing = manifest_path.read_text(encoding="utf-8")
        lines = existing.split("\n")
        if GENERATED_TABLE_START in lines and GENERATED_TABLE_END in lines:
            start = lines.index(GENERATED_TABLE_START)
            end = lines.index(GENERATED_TABLE_END)
            if end < start:
                raise ValueError(
                    f"Refusing to write manifest: {GENERATED_TABLE_END} appears before "
                    f"{GENERATED_TABLE_START} in {manifest_path} (corrupt markers)."
                )
            new_lines = lines[:start] + block + lines[end + 1:]
            md_text = "\n".join(new_lines)
        else:
            # Legacy manifest with no generated region: insert the block
            # directly after the title line, preserving every other line
            # byte-for-byte. The generator never rewrites hand content.
            if not lines or not lines[0].startswith("# "):
                raise ValueError(
                    f"Refusing to write manifest: existing {manifest_path} has no "
                    "generated-table markers and no '# ...' title line to anchor the insert."
                )
            new_lines = [lines[0], ""] + block + lines[1:]
            md_text = "\n".join(new_lines)
    else:
        md_text = "\n".join(["# Third-Party Asset Licenses", ""] + block) + "\n"

    manifest_path.write_text(md_text, encoding="utf-8")
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    (VENDOR_DIR / "vendor_manifest.json").write_text(manifest_text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Mirror verified CC0/MIT/OFL asset packs into godot4-asset-vault.",
        epilog="Default (no flags) is a dry run: nothing is deleted, cloned, or written. Pass --force to perform a real sync.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Print what would change without changing anything (this is also the default).")
    mode.add_argument(
        "--force",
        action="store_true",
        help="Perform the real sync. This is the ONLY mode that deletes existing pack directories and clones upstream repos.",
    )
    parser.add_argument("--only", nargs="*", choices=["fonts", "sprites"], help="Filter sync groups.")
    args = parser.parse_args()

    # --force is the sole opt-in to the destructive path. Anything else --
    # bare invocation included -- is a dry run.
    dry_run = not args.force
    if dry_run:
        print("DRY RUN -- no files will be deleted, cloned, or written. Pass --force to perform the sync.")

    selected = set(args.only) if args.only else {"fonts", "sprites"}
    records: list[dict] = []

    for spec in SPECS:
        if spec.group in selected:
            records.append(sync_repo(spec, dry_run=dry_run))

    write_licenses_and_manifest(records, dry_run=dry_run)
    print(f"Sync complete ({len(records)} packs processed).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
