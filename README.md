# Godot 4 Asset Vault

Shared, deterministic 2D/UI/shader/audio asset repository for **GhostMan612** Godot 4 games and companion apps.

## Autonomous Asset Forge (MCP)

This repo is also a standalone **asset forge daemon**. Attach it from any project over MCP and call `forge_full_package` with a brief — sprites, backgrounds, splash screens, UI, TCS-routed audio, and a ZIP of Play Store listing assets (app icon, feature graphic, screenshots) are generated into vault-owned `generated_bundles/`, never into your working repo. The Android bundle is **not** a submittable Play Store package: it contains listing assets only — no AAB, no zipalign, no AndroidManifest, no signing (a real Android export is future work).

- Setup + tool catalog: [docs/FORGE_MCP.md](docs/FORGE_MCP.md)
- Drop-in client config: [mcp-config.example.json](mcp-config.example.json)
- Verify: `python tools/audio_studio_mcp_server.py --self-test`

## Initial Drop: `tacplanshooter/`

Built specifically for **TacPlanShooter** (Godot 4.0, `gl_compatibility` OpenGL ES 3.0, `msaa_2d=0`, portrait Android):

| Folder | Contents |
| --- | --- |
| `tacplanshooter/tilesets/` | `penthouse_floors_tileset.png` (512x256, 8x4 x 64px) & `tactical_walls_cover_tileset.png` (512x256, 8x4 x 64px) |
| `tacplanshooter/resources/` | Ready-to-drop Godot 4.0 `.tres` resources: `penthouse_tileset.tres` (collision polygons pre-wired on physics layer 0), `operators_frames.tres`, `hostiles_frames.tres`, `props_fx_frames.tres` |
| `tacplanshooter/textures/` | 5 seamless 256x256 textures (concrete, penthouse hardwood, metal grate, tactical blueprint grid overlay, fog-of-war value noise) |
| `tacplanshooter/sprites/` | `operators_sheet.png`, `hostiles_sheet.png`, `props_and_fx_sheet.png` (each 256x256, 4x4 x 64px, `+X` Godot 2D forward orientation) |
| `tacplanshooter/ui/icons/` | 20 tactical UI icons in both 64x64 PNG and scalable SVG (`DRAW`/`TAP`, Breach, Flashbang, Smoke, Stairs Up/Down, Briefing/Intel/Roster/Kit/Team, Replay controls, LAN Co-op, Shield, Target, Waypoint, Lock) |
| `tacplanshooter/ui/themes/` | `tactical_hud_theme.tres` dark slate/cyan/amber Godot 4 UI theme |
| `tacplanshooter/shaders/` | 4 `gl_compatibility`-safe `canvas_item` shaders (fog of war, hit flash, blueprint grid, selection pulse) |
| `tacplanshooter/audio/sfx/` | 8 mono 16-bit 44.1 kHz WAV tactical UI & gameplay SFX |

## Packs

The vault is six content packs, one catalog: [`packs.json`](packs.json) (built by `tools/build_pack_catalog.py`). Each entry pins a pack **version**, file count, total bytes, a SHA-256 content digest, provenance, and the command that regenerates it. Full reference — including how to consume a pack by name+version and the versioning policy — is in [docs/PACKS.md](docs/PACKS.md).

| Pack | Version | Files | Size | Provenance |
| --- | --- | --- | --- | --- |
| `tacplanshooter` | 1.0.0 | 87 | 0.8 MB | Original procedural art + packed audio |
| `tacplanshooter_hd` | 1.0.0 | 77 | 33 MB | Pre-existing sheet art + generated `.tres` |
| `sovereign_nodes_hd` | 1.0.0 | 73 | 25 MB | Pre-existing sheet art + generated `.tres` |
| `pathfinder_god_hd` | 1.0.0 | 21 | 3.8 MB | Sliced from raw art in `pathfinder_god_hd/raw/` |
| `themes` | 1.0.0 | 60 | 64 KB | Mixed: CC0 floor atlases + procedural walls/props |
| `vendor` | 1.0.0 | 564 | 88 MB | CC0 1.0 vendor packs (Poly Haven, ambientCG, superpowers, 0x72) |

Verify a pack before using it:

```bash
python3 tools/build_pack_catalog.py --pack tacplanshooter_hd --version 1.0.0
python3 tools/build_pack_catalog.py --check   # verify all six packs
```

### `tacplanshooter` (v1.0.0)

The original TacPlanShooter pack (Godot 4.0, `gl_compatibility`): penthouse tilesets, sprites, shaders, materials, UI theme and icons, and packed audio cues. Regenerate with `python3 tools/bootstrap_vault.py` (tilesets + `manifest.json`, 71 assets) and `python3 tools/pack_audio_assets.py --cue-sheet audio/cue_sheet.json` (audio). See [Initial Drop](#initial-drop-tacplanshooter) below for the folder contents.

### `tacplanshooter_hd` (v1.0.0)

HD 2.5D pack for TacPlanShooter: `CanvasTexture` / `TileSet` / `SpriteFrames` resources, 8-direction unit atlases, screens and shaders. The `.tres` resources are reproducible byte-identically with `python3 tools/pack_hd_25d_resources.py`; the sheet PNGs are pre-existing art and are not regenerated. The 8-direction unit atlases are sliced from `tacplanshooter_hd/raw/` by `python3 tools/pack_8dir_sprite3d_atlas.py` (known drift: re-running regenerates PNGs whose pixels differ from the committed sheets; the `.tres` resources reproduce byte-identically). The Android launcher icons (`android_icons/`, mipmap + adaptive sets) and splash screens (`screens/`) are the canonical sets for the game's Android export, consumed downstream by the game repo — no vault tool reads them. Per-pack manifests: `manifest_25d_hd.json`, `units_8dir_manifest.json`.

### `sovereign_nodes_hd` (v1.0.0)

HD 2.5D pack for Sovereign Nodes: same resource types as `tacplanshooter_hd`, plus the Grand Censor boss sheets, app icons and screens. Regenerate the `.tres` resources with `python3 tools/pack_hd_25d_resources.py`. The Grand Censor has a ROSTER entry but no raw file — its sheets are hand-authored art. The Android launcher icons (`app_icons/`, mipmap + adaptive sets) and splash screens (`screens/`) are the canonical sets for the game's Android export, consumed downstream — the vault is the only copy; no vault tool reads them. Per-pack manifests: `manifest_sovereign_nodes_hd.json`, `hd_expansion_manifest.json`.

### `pathfinder_god_hd` (v1.0.0)

Token sheets and HUD/UI components for the Pathfinder God tabletop hub, sliced from `pathfinder_god_hd/raw/tokens_raw.jpg` and `hud_ui_raw.jpg` by `python3 tools/pack_pathfinder_god_pack.py`. Known drift: re-running regenerates PNGs whose pixels differ from the committed sheets (packed with a different pipeline version) — do not re-run to "fix" the pack. Manifest: `pack_manifest.json`.

### `themes` (v1.0.0)

Five theme atlases (`tactical_compound`, `industrial_warehouse`, `moonbase_lab`, `bank_vault`, `ancestral_crypt`): floor, wall and props atlases + normal maps, with `themes/registry.json` and `theme_registry.gd` for Godot. Provenance is per file: floor atlases are CC0 (sparklinlabs superpowers packs, seloc0des 0x72 DungeonTileset II), wall/props atlases are original procedural art — see `PROVENANCE.md` and each theme's `theme_meta.json`. Regenerate with `python3 tools/pack_cc0_themes.py` (floors) and `python3 tools/build_theme_packs.py` (walls/props).

### `vendor` (v1.0.0)

Vendored third-party packs — 60% of the tree by file count: CC0 top-down art (`vendor/cc0_topdown/`), tactical fonts, and CC0 PBR materials (`vendor/pbr_materials/`, Poly Haven + ambientCG). Licenses and upstream sources are in `THIRD_PARTY_LICENSES.md`; per-material record in `vendor/pbr_manifest.json`. Regenerate (network) with `python3 tools/sync_cc0_pbr_api.py` and `python3 tools/sync_external_vault.py`, only from the verified sources listed there.

## Godot 4 Import Notes

- **Drop-in `.tres` Resources:** Copy the `tacplanshooter/` folder into your Godot project root so `res://tacplanshooter/...` paths resolve automatically. `penthouse_tileset.tres` maps physics collision layer 0 to all solid walls, closed doors, pillars, and cover while leaving floor tiles and open doorways walkable.
- **Sprites & Tilesets:** Import with `Mipmaps: Off`, `Filter: Linear` (or `Nearest` for crisp pixel lock), `Compress Mode: Lossless` for UI icons and `VRAM Compressed` for 256x256 seamless floor textures.
- **Shaders:** All `.gdshader` files use pure `canvas_item` math with zero MSAA or Forward+ dependencies.

## Regenerating Assets

```bash
pip install -r requirements.txt
python3 tools/bootstrap_vault.py
```

## Manifests

Two different manifests cover two different scopes — neither covers the whole repo:

- `ASSET_MANIFEST.json` — the hashed inventory: 352 entries with SHA-256, byte size, dimensions, and provenance. It covers the five theme atlas PNGs in `themes/` (25 files) and the vendored CC0 top-down packs in `vendor/cc0_topdown/` (327 files). Regenerate it with `python3 tools/build_all_assets.py`; re-running reproduces the file byte-for-byte.
- `manifest.json` — the TacPlanShooter pack catalog: 67 entries for `tacplanshooter/` only, with no hashes.

`tacplanshooter_hd/`, `sovereign_nodes_hd/`, `pathfinder_god_hd/`, the rest of `vendor/`, and the other top-level packs are indexed in neither manifest yet.

HD 2.5D pack resources (Sovereign Nodes HD / TacPlanShooter HD) are
regenerated by `python3 tools/pack_hd_25d_resources.py`; defect-enemy sheets
(including the Grand Censor `.tres` files) by
`python3 tools/pack_defect_anim_sheets.py`; Pathfinder God tokens and HUD by
`python3 tools/pack_pathfinder_god_pack.py`; the 8-direction unit atlases by
`python3 tools/pack_8dir_sprite3d_atlas.py`. Re-running the latter three
regenerates PNGs whose pixels differ from the committed art in this
environment (see `PROVENANCE.md`); the `.tres` outputs are byte-identical.

Verify the tree with `python3 tools/verify_assets.py` (dangling
`ext_resource` refs, `.import` sidecars, shader wiring) and the pack
catalog with `python3 tools/build_pack_catalog.py --check`.

Scan the tree for leaked secrets / API keys with
`python3 tools/leak_scan.py` (G5 gate: exits 0 on a clean tree, 1 on a
finding; the same step runs in the Forge Check workflow, and
`.pre-commit-config.yaml` runs it `--staged` before each commit).
