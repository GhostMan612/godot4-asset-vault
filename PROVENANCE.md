# Asset Provenance

Theme atlases under `themes/<theme_id>/` are **CC0_CURATED**, packed from verified
artist-drawn CC0 sources via `tools/pack_cc0_themes.py`:

- `tactical_compound`, `industrial_warehouse`, `moonbase_lab` —
  [sparklinlabs/superpowers-asset-packs](https://github.com/sparklinlabs/superpowers-asset-packs)
  (`top-down-shooter/`, `space-shooter/`), CC0 1.0.
- `bank_vault`, `ancestral_crypt` —
  [seloc0des/godot-dungeon-starter](https://github.com/seloc0des/godot-dungeon-starter)
  (`game/art/`, 0x72 DungeonTileset II), CC0.

Normal maps are generated locally from the CC0 albedo via Sobel gradients. Other vault
content is ORIGINAL_PROCEDURAL or CC0/MIT as recorded in `ASSET_MANIFEST.json` and
`THIRD_PARTY_LICENSES.md`. No unclear-license art is redistributed.

## Vendored SELODEV Dungeon Starter — vault divergence (P14)

`vendor/cc0_topdown/dungeon/` is a vendored copy of
[seloc0des/godot-dungeon-starter](https://github.com/seloc0des/godot-dungeon-starter)
(MIT kit, CC0 art). The vendored copy is **incomplete against upstream**: it
ships no `addons/` (the 14 SELODEV Lite systems), no `game/dungeon/*.gd`, no
`game/dungeon/*.tres`, no `chassis/`, and no `content/quests.json`, so
`game/world_dungeon.tscn` could not load as vendored (69 dangling
`ext_resource` refs). Per Glenn's decision the demo was re-rooted, not
deleted, and the vendored copy now differs from upstream as follows:

- **Re-rooted (7 files):** every `res://game/...` reference in
  `game/world_dungeon.tscn` and `game/art/{dungeon_tiles,goblin_frames,
  healer_frames,player_frames,skeleton_frames,kenney/kenney_tiles}.tres` now
  points at its real path under `res://vendor/cc0_topdown/dungeon/game/...`,
  and every `res://addons/...` reference in the scene points at
  `res://vendor/cc0_topdown/dungeon/addons/...`. No gameplay logic changed.
- **Vault-added stubs (11 files, not upstream):** the scripts and resources
  the scene needs but the vendored copy never contained were created as
  minimal stubs that preserve only the interface the scene sets (base class +
  exported properties) and implement no gameplay — the demo loads, but
  movement, enemy AI, combat, stats, loot, quests, and save/load are inert:
  `game/dungeon/{dungeon_player,dungeon_enemy,dungeon_hud}.gd`,
  `game/dungeon/{attack_stat,crypt_loot}.tres` (empty Resources — upstream's
  Attack value and weighted drop table are not recoverable from the vendored
  copy), `addons/controller_lite/top_down_mover_lite.gd`,
  `addons/enemy_ai_lite/brain_lite.gd`,
  `addons/combat_lite/{health_lite,hurtbox_lite,hitbox_lite}.gd`,
  `addons/stats_skills_lite/stats_component_lite.gd`. Each stub file carries a
  header comment saying it was added by the vault and is not upstream.
  Restoring real gameplay means re-vendoring the missing upstream files
  (or the Lite systems from their own repos) and replacing these stubs.
- **Left alone:** the nonstandard uids on the scene/resources
  (`uid://cfsdungtiles1`, `uid://cfsworlddun01`, …) — they do not block the
  offline path audit and are only confirmable by a real Godot load.
  The vendored standalone `project.godot` was also left alone: its `res://`
  paths (main scene, autoloads, plugins) are correct when the folder is
  opened as its own Godot project, and the vault verifier does not audit it.
  Its autoloads still point at files that do not exist in the vendored copy
  (`chassis/`, the other Lite systems); opening the demo standalone will
  still fail until those are re-vendored.
