# Pack catalog

The vault is six content packs, listed in [`packs.json`](../packs.json)
(one entry per pack: name, version, file count, total bytes, SHA-256
content digest, provenance, regeneration command). The catalog is built
by `tools/build_pack_catalog.py`; this page is the consumer reference.

## Consuming a pack by name + version

A pack is an on-disk directory, and the catalog is the pin: name a pack
and a version, verify the bytes match the catalog digest, and only then
use the files.

```bash
# Verify one pack (exits 0 and prints the path only on a match)
python3 tools/build_pack_catalog.py --pack tacplanshooter_hd --version 1.0.0
# tacplanshooter_hd

# Verify every pack in the catalog
python3 tools/build_pack_catalog.py --check
```

A failed verification exits 1 and says why: unknown pack name, a
version the catalog has no entry for, a missing directory, or a digest
mismatch (the pack changed since the catalog was built — added,
removed, or edited file). Never consume a pack that fails verification:
re-pull the repo or rebuild the catalog instead of guessing which copy
is right.

To use a verified pack in a Godot project, copy the pack directory
into the project root so its `res://<pack>/...` paths resolve (the
same drop-in rule as `tacplanshooter/` in the README). The vault does
not publish packs as archives; the catalog digest is the integrity
check on the checked-in tree.

## How the digest works

A pack's `sha256` is SHA-256 over the sorted sha256sum-style listing
of the pack directory — one line per file, `<file-sha256>  <path>`,
paths relative to the pack root, every regular file included
(including `.import` sidecars and manifests). Any added, removed, or
changed file changes the digest. Recompute it with:

```bash
python3 -c "
from pathlib import Path
from tools.build_pack_catalog import pack_digest
print(pack_digest(Path('themes'))[0])
"
```

## Versioning policy

Versions are `1.0.0` for all six packs at catalog creation — no pack
has ever had a version before. The version bumps when the pack's
contents change, and the catalog is regenerated in the same change:

- Patch bump (`1.0.1`): file content changed, pack layout unchanged.
- Minor bump (`1.1.0`): files added or removed, same pack purpose.
- Major bump (`2.0.0`): pack renamed, restructured, or repurposed.

The digest is the real pin (a version without a matching digest
verifies nothing); the version is the human handle for it. To release
a new version of a pack: change the files, bump `INITIAL_VERSION` for
that pack in `tools/build_pack_catalog.py` (or the per-pack version
once versions diverge), rebuild the catalog, and commit both together.

## Regenerating packs

Each catalog entry lists the command(s) that regenerate it. Two
caveats are recorded in the catalog itself and in `PROVENANCE.md`:

- `tacplanshooter_hd` / `sovereign_nodes_hd`: the generator
  (`tools/pack_hd_25d_resources.py`) reproduces only the `.tres`
  resources, byte-identically; the sheet PNGs are pre-existing art.
- `pathfinder_god_hd`: re-running `tools/pack_pathfinder_god_pack.py`
  regenerates PNGs whose pixels differ from the committed sheets
  (packed with a different pipeline version). Do not re-run to "fix"
  the pack.
- `tacplanshooter_hd` 8-direction unit atlases: re-running
  `tools/pack_8dir_sprite3d_atlas.py` regenerates PNGs whose pixels
  differ from the committed sheets (same drift class); the `.tres`
  resources reproduce byte-identically.
- `vendor`: regeneration re-downloads from upstream (network) — only
  from the verified sources in `THIRD_PARTY_LICENSES.md`.

## Android icons and splash screens

The HD packs each carry their game's Android launcher icons and
splash screens (`tacplanshooter_hd/android_icons/` + `screens/`,
`sovereign_nodes_hd/app_icons/` + `screens/` — 20 files: mipmap and
adaptive icon sets plus loading/title screens). No vault tool reads
them: they are the canonical sets for the games' Android exports,
consumed downstream by the game repos. The TacPlanShooter set is
byte-identical to the copy vendored in the TacPlanShooter repo; the
Sovereign Nodes set exists only in the vault. They are kept (not
deleted) because the masters — the 512 px launcher icons and the
splash screens — have no regenerator in this repo; the mipmap sets
are resizes of those masters. Do not delete them to "clean up" without
confirming the downstream games hold copies first.

## Rebuilding the catalog

```bash
python3 tools/build_pack_catalog.py          # rewrite packs.json
python3 tools/build_pack_catalog.py --check   # verify it against the tree
```

CI (Forge Check) runs `--check`, so a PR that changes pack contents
without rebuilding the catalog fails the gate.
